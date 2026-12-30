"""Draws the contribution graph for the profile README, from the numbers on github.com.

    python contributions.py

Fills the pictures in contributions/ (made by build.py) with the current calendar and saves
them to assets/. A GitHub Action runs this every few minutes, so it only uses the standard library.

With a GITHUB_TOKEN, as in the Action, the numbers come from GitHub's API and the year ends
today in Cairo, so the total matches what Fady sees when signed in. Without one they come from
the public profile page, whose year ends today in UTC: after midnight in Cairo, it leaves out
the new day for a few hours.
If neither can be read, it stops with an error and leaves the last pictures alone.
"""
import json
import os
import re
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

USER = 'Fadij1'
HOME = 'Africa/Cairo'
HERE = Path(__file__).parent


LEVELS = ['NONE', 'FIRST_QUARTILE', 'SECOND_QUARTILE', 'THIRD_QUARTILE', 'FOURTH_QUARTILE']
QUERY = """
query($user: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $user) {
    year: contributionsCollection { ...days }
    latest: contributionsCollection(from: $from, to: $to) { ...days }
  }
}
fragment days on ContributionsCollection {
  contributionCalendar { weeks { contributionDays { date contributionCount contributionLevel } } }
}"""


def request(url, data=None, **headers):
    headers = {'User-Agent': 'profile-readme', **headers}
    with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=30) as response:
        return response.read().decode('utf-8')


def from_api(token):
    # The API's year ends today in UTC. Also ask for the next day, which may have begun in Cairo.
    now = datetime.now(timezone.utc)
    span = {'from': f'{now:%Y-%m-%d}T00:00:00Z', 'to': f'{now + timedelta(days=1):%Y-%m-%d}T23:59:59Z'}
    body = json.dumps({'query': QUERY, 'variables': {'user': USER, **span}}).encode()
    answer = json.loads(request('https://api.github.com/graphql', body, Authorization=f'Bearer {token}'))
    if answer.get('errors'):
        raise SystemExit(f'GitHub API: {answer["errors"]}')
    return count(answer['data']['user'], now.astimezone(ZoneInfo(HOME)).date())


def count(user, today):
    """The total and {date: level} for the weeks from a year ago up to today."""
    first = today - timedelta(days=365)
    first -= timedelta(days=first.isoweekday() % 7)  # back to a Sunday, like GitHub's own graph
    total, days = 0, {}
    known = {day['date']: day for part in ('year', 'latest')
             for week in user[part]['contributionCalendar']['weeks'] for day in week['contributionDays']}
    for day in known.values():
        when = date.fromisoformat(day['date'])
        if first <= when <= today:
            total += day['contributionCount']
            days[when] = LEVELS.index(day['contributionLevel'])
    return f'{total:,}', days


def from_page():
    page = request(f'https://github.com/users/{USER}/contributions')
    total = re.search(r'([\d,]+)\s+contributions?\s+in the last year', page)
    days = {}
    for cell in re.findall(r'<td[^>]*data-date[^>]*>', page):
        day, level = re.search(r'data-date="([\d-]+)"', cell), re.search(r'data-level="([0-4])"', cell)
        days[date.fromisoformat(day[1])] = int(level[1])
    return total and total[1], days


def fetch():
    """The total, and the calendar as weeks of (date, level 0-4), Sunday first."""
    token = os.environ.get('GITHUB_TOKEN')
    total, days = from_api(token) if token else from_page()
    if not total or not 360 <= len(days) <= 372:
        raise SystemExit(f'Unexpected answer from GitHub: total {total}, {len(days)} days')
    weeks = []
    for day in sorted(days):
        if not weeks or day.isoweekday() == 7:
            weeks.append([])
        weeks[-1].append((day, days[day]))
    return total, weeks


def write(glyphs, text, size, x, y, fill):
    """Text as outlines (GitHub shows no web fonts). Returns the markup and where it ends."""
    out = ''
    for ch in text:
        advance, path = glyphs[ch]
        out += f'<path transform="translate({x:.2f} {y:.2f}) scale({size / 1000:g})" d="{path}"/>'
        x += advance * size / 1000
    return f'<g fill="{fill}">{out}</g>', x


def months(weeks):
    """(week index, name) wherever a new month starts, unless there's no room for the name."""
    starts = [(i, week[0][0]) for i, week in enumerate(weeks) if i == 0 or week[0][0].month != weeks[i - 1][0][0].month]
    ends = [i for i, _ in starts[1:]] + [len(weeks)]
    return [(i, day.strftime('%b')) for (i, day), end in zip(starts, ends) if end - i >= 3]


def draw(template, layout, glyphs, colors, total, weeks):
    count, end = write(glyphs['serif'], total, layout['size'], layout['x'], layout['y'], colors['text'])
    grid, pitch, per_row = '', layout['pitch'], layout['weeks_per_row']
    cell, radius = pitch * .78, pitch * .17
    for row, top in enumerate(layout['rows']):
        part = weeks[row * per_row:(row + 1) * per_row]
        for i, name in months(part):
            grid += write(glyphs['sans'], name, 12, layout['x'] + i * pitch, top - 10, colors['dim'])[0]
        for i, week in enumerate(part):
            quiet = active = ''
            for day, level in week:
                x, y = layout['x'] + i * pitch, top + day.isoweekday() % 7 * pitch
                box = f'<rect x="{x:.2f}" y="{y:.2f}" width="{cell:.2f}" height="{cell:.2f}" rx="{radius:.2f}"'
                if level:
                    active += f'{box} fill-opacity="{(.38, .6, .8, 1)[level - 1]}"/>'
                else:
                    quiet += f'{box}/>'
            grid += f'<g fill="{colors["empty"]}">{quiet}</g>'
            if active:
                delay = layout['begins'] + (row * per_row + i) * .045
                grid += f'<g fill="{colors["brass"]}" class="glint" style="animation-delay:{delay:.2f}s">{active}</g>'
    return (template.replace('<!--total-->', count).replace('<!--grid-->', grid)
            .replace('AFTER_TOTAL', f'{end + layout["size"] * .2:.2f}').replace('TOTAL', total))


def main():
    total, weeks = fetch()
    data = json.loads((HERE / 'contributions/layout.json').read_text('utf-8'))
    for theme, colors in data['colors'].items():
        for variant, layout in data['layouts'].items():
            name = f'contributions{variant}-{theme}.svg'
            template = (HERE / 'contributions' / name).read_text('utf-8')
            picture = draw(template, layout, data['glyphs'], colors, total, weeks)
            (HERE / 'assets' / name).write_text(picture, encoding='utf-8', newline='\n')
    print(f'{total} contributions, {len(weeks)} weeks')


if __name__ == '__main__':
    main()
