#!/usr/bin/env python3
"""Generates social media posts for a release listed in BiisienLinkit.txt.

Run without arguments to pick the release, links and platform from a menu. Only
the posts go to stdout, so the output can be piped, e.g. to a clipboard tool.
"""
import argparse
import contextlib
import importlib.util
import os
import re
import sys
import unicodedata
from urllib.parse import urlsplit

LINKS_FILE = 'BiisienLinkit.txt'
HASHTAGS = ['#ArcticMusicProject', '#synthpop', '#electronicmusic']
# Used on X when only one link is selected
X_SINGLE_LINK_HASHTAGS = ['#music', '#electronic']
X_HANDLES = {
    'YouTube': '@YouTube',
    'YouTube Music': '@youtubemusic',
    'Spotify': '@Spotify',
    'SoundCloud': '@SoundCloud',
    'Bandcamp': '@Bandcamp',
    'Apple Music': '@AppleMusic',
    'Deezer': '@Deezer',
    'Tidal': '@TIDAL',
}
TAGLINE = 'Melodic electronic music from Finland 🇫🇮'
URL_REGEX = re.compile(r'https?://\S+')


def x_length(text):
    """X counts every URL as 23 and e.g. emojis as 2 characters."""
    text = URL_REGEX.sub('u' * 23, unicodedata.normalize('NFC', text))
    single = ((0, 4351), (8192, 8205), (8208, 8223), (8242, 8247))
    return sum(1 if any(a <= ord(c) <= b for a, b in single) else 2 for c in text)


def bluesky_length(text):
    """The Bluesky app shortens the visible part of pasted URLs."""
    def shorten(match):
        url = urlsplit(match.group())
        path = match.group().split(url.netloc, 1)[1]
        path = '' if path == '/' else path
        return url.netloc + (path[:13] + '...' if len(path) > 15 else path)
    return len(URL_REGEX.sub(shorten, text))


def mastodon_length(text):
    """Mastodon counts every URL as 23 characters."""
    return len(URL_REGEX.sub('u' * 23, text))


# Key: (name, maximum length, length function)
PLATFORMS = {
    'x': ('X', 280, x_length),
    'bluesky': ('Bluesky', 300, bluesky_length),
    'mastodon': ('Mastodon', 500, mastodon_length),
    'facebook': ('Facebook', 63206, len),
    'instagram': ('Instagram', 2200, len),
}


def info(message=''):
    print(message, file=sys.stderr)


def load_releases(include_skipped):
    """Uses the parser of update-song-links.py, so that the format is defined only once."""
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('update_song_links', 'update-song-links.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with contextlib.redirect_stdout(sys.stderr):
        songs = module.parse_songs(LINKS_FILE)
    return [song for song in songs if song['links'] and (include_skipped or not song['skip'])]


def find_release(releases, query):
    """Finds a release by its number in the list, its title or a unique part of the title."""
    if query.isdecimal() and 1 <= int(query) <= len(releases):
        return releases[int(query) - 1]
    query = query.lower()
    matches = [r for r in releases if r['title'].lower() == query]
    matches = matches or [r for r in releases if query and query in r['title'].lower()]
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise ValueError('Ambiguous release: ' + ', '.join(r['title'] for r in matches))
    raise ValueError(f"No such release: '{query}'")


def find_platforms(query):
    keys = list(PLATFORMS)
    query = query.lower()
    if query in ('', 'all'):
        return keys
    if query in PLATFORMS:
        return [query]
    if query.isdecimal() and 1 <= int(query) <= len(keys):
        return [keys[int(query) - 1]]
    raise ValueError(f"No such platform: '{query}'")


def find_links(links, query):
    """Finds links by comma-separated numbers, ranges or (unique parts of) service names.

    The links are returned in the order they were selected.
    """
    services = list(links)
    if query.strip().lower() in ('', 'all'):
        return links
    # Numbers can be separated also by spaces, but names may contain them
    query = re.sub(r'(?<=\d)\s*-\s*(?=\d)', '-', query)
    query = re.sub(r'(?<=\d)\s+(?=\d)', ',', query)
    selected = []
    for item in filter(None, (item.strip().lower() for item in query.split(','))):
        if match := re.fullmatch(r'(\d+)(?:-(\d+))?', item):
            first, last = int(match[1]), int(match[2] or match[1])
            if not 1 <= first <= last <= len(services):
                raise ValueError(f"No such link: '{item}'")
            selected.extend(services[first - 1:last])
            continue
        matches = [s for s in services if s.lower() == item] or [s for s in services if item in s.lower()]
        if not matches:
            raise ValueError(f"No such link: '{item}' (available: {', '.join(services)})")
        if len(matches) > 1:
            raise ValueError(f"Ambiguous link: '{item}' ({', '.join(matches)})")
        selected.append(matches[0])
    if not selected:
        raise ValueError('No links selected')
    return {service: links[service] for service in selected}


def ask(prompt, find):
    while True:
        print(prompt, end='', file=sys.stderr, flush=True)
        try:
            return find(input().strip())
        except ValueError as e:
            info(e)


def print_releases(releases, file):
    for number, release in enumerate(releases, 1):
        print(f"{number:3}. {release['title']} ({len(release['links'])} links)", file=file)


def split_title(release):
    """Returns the quoted title without the EP suffix, and whether the release is an EP."""
    title = release['title']
    return f"'{title.removesuffix(' (EP)')}'", title.endswith(' (EP)')


def create_headline(release):
    title, is_ep = split_title(release)
    if release['archived']:
        return f"🎧 From the Arctic Music Project archives: {title}{' EP' if is_ep else ''}"
    return f"❄️ New {'EP' if is_ep else 'single'} {title} is out now!"


def create_x_single_link_post(release, links, hashtags):
    title, is_ep = split_title(release)
    (service, url), = links.items()
    post = f"{title}{' EP' if is_ep else ''} is released on {X_HANDLES.get(service, service)}: {url}"
    return ' '.join([post, *(X_SINGLE_LINK_HASHTAGS if hashtags else [])])


def create_posts(release, links, platform, text, hashtags):
    """Returns the text as a list of posts: more than one if everything doesn't fit in one."""
    if platform == 'x' and len(links) == 1 and not text:
        return [create_x_single_link_post(release, links, hashtags)]

    name, limit, length = PLATFORMS[platform]
    link_lines = '\n'.join(f'{service}: {url}' for service, url in links.items())
    tags = '\n\n' + ' '.join(hashtags) if hashtags else ''

    headline = text or create_headline(release)
    bodies = [f'{headline}\n\n{link_lines}']
    if not text:
        bodies.insert(0, f'{headline}\n{TAGLINE}\n\n{link_lines}')
    for body in bodies:
        if length(body + tags) <= limit:
            return [body + tags]

    # Start a thread. The hashtags always go to the first post, as that's the one people find.
    posts = ['']
    for line in bodies[0].split('\n'):
        suffix = tags if len(posts) == 1 else ''
        if posts[-1] and length(posts[-1] + '\n' + line + suffix) > limit:
            posts.append('')
            suffix = ''
        posts[-1] = (posts[-1] + '\n' + line).lstrip('\n')
        if length(posts[-1] + suffix) > limit:
            raise ValueError(f'{name}: a line does not fit in the limit of {limit} characters: {line}')
    posts[0] = posts[0].rstrip() + tags
    return [post.strip() for post in posts]


def main():
    parser = argparse.ArgumentParser(description='Generate social media posts for a release.')
    parser.add_argument('release', nargs='?', help='number or (part of the) title; asked if omitted')
    parser.add_argument('-p', '--platform', choices=[*PLATFORMS, 'all'], help='asked if omitted and no release is given, otherwise all')
    parser.add_argument('-s', '--links', metavar='LINKS',
                        help='links to include, in the given order, e.g. "spotify,bandcamp" or "1,3-5"; asked if omitted and no release is given, otherwise all')
    parser.add_argument('-t', '--text', help='custom opening text')
    parser.add_argument('--no-hashtags', action='store_true', help='leave out the hashtags')
    parser.add_argument('--all', action='store_true', help='include also releases marked with !SKIP')
    parser.add_argument('-l', '--list', action='store_true', help='list the releases and exit')
    args = parser.parse_args()

    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    releases = load_releases(args.all)

    if args.list:
        print_releases(releases, sys.stdout)
        return

    if args.release is not None:
        release = find_release(releases, args.release)
        links = find_links(release['links'], args.links or 'all')
        platforms = find_platforms(args.platform or 'all')
    else:
        print_releases(releases, sys.stderr)
        release = ask('Release: ', lambda query: find_release(releases, query))
        if args.links:
            links = find_links(release['links'], args.links)
        else:
            info()
            for number, service in enumerate(release['links'], 1):
                info(f'{number:3}. {service}')
            links = ask('Links in the desired order, e.g. 3,1,4-5 [all]: ', lambda query: find_links(release['links'], query))
        if args.platform:
            platforms = find_platforms(args.platform)
        else:
            info()
            for number, (name, _, _) in enumerate(PLATFORMS.values(), 1):
                info(f'{number:3}. {name}')
            platforms = ask('Platform [all]: ', find_platforms)

    for platform in platforms:
        name, limit, length = PLATFORMS[platform]
        posts = create_posts(release, links, platform, args.text, [] if args.no_hashtags else HASHTAGS)
        for number, post in enumerate(posts, 1):
            part = f' {number}/{len(posts)}' if len(posts) > 1 else ''
            info(f'\n--- {name}{part} ({length(post)}/{limit}) ---')
            print(post, flush=True)
            if number < len(posts):
                print(flush=True)


if __name__ == '__main__':
    try:
        main()
    except ValueError as e:
        sys.exit(f'Error: {e}')
    except (KeyboardInterrupt, EOFError):
        sys.exit('\nCancelled')
