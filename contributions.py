"""Draws the contribution graph for the profile README, from the numbers on github.com.

    python contributions.py

Fills the pictures in contributions/ (made by build.py) with the current calendar and saves
them to assets/. A GitHub Action runs this every day, so it only uses the standard library.
If GitHub's page can't be read, it stops with an error and leaves the last pictures alone.
"""
import json
import re
import urllib.request
from datetime import date
from pathlib import Path

USER = 'Fadij1'
HERE = Path(__file__).parent


def fetch():
    """The total, and the calendar as weeks of (date, level 0-4), Sunday first."""
    request = urllib.request.Request(f'https://github.com/users/{USER}/contributions', headers={'User-Agent': 'profile-readme'})
    with urllib.request.urlopen(request, timeout=30) as response:
        page = response.read().decode('utf-8')
    total = re.search(r'([\d,]+)\s+contributions?\s+in the last year', page)
    days = {}
    for cell in re.findall(r'<td[^>]*data-date[^>]*>', page):
        day, level = re.search(r'data-date="([\d-]+)"', cell), re.search(r'data-level="([0-4])"', cell)
        days[date.fromisoformat(day[1])] = int(level[1])
    if not total or not 360 <= len(days) <= 372:
        raise SystemExit(f'Unexpected contributions page: total {total}, {len(days)} days')
    weeks = []
    for day in sorted(days):
        if not weeks or day.isoweekday() == 7:
            weeks.append([])
        weeks[-1].append((day, days[day]))
    return total[1], weeks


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
