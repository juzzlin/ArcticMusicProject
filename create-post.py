#!/usr/bin/env python3
"""Generates social media posts for a release listed in BiisienLinkit.txt.

Run without arguments to pick the release and platform from a menu. Only the
posts go to stdout, so the output can be piped, e.g. to a clipboard tool.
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


def create_posts(release, platform, text, hashtags):
    """Returns the text as a list of posts: more than one if the links don't fit in one."""
    name, limit, length = PLATFORMS[platform]
    if not text:
        text = f"🎵 Listen to '{release['title']}'!" if release['archived'] else f"🎵 '{release['title']}' is out now!"
    body = text + '\n\n' + '\n'.join(f'{service}: {url}' for service, url in release['links'].items())

    # Rather drop hashtags than start a thread
    for count in range(len(hashtags), -1, -1):
        post = (body + '\n\n' + ' '.join(hashtags[:count])).strip()
        if length(post) <= limit:
            if count < len(hashtags):
                info(f"{name}: dropped {' '.join(hashtags[count:])} to fit in one post")
            return [post]

    posts = ['']
    for line in (body + '\n\n' + ' '.join(hashtags)).strip().split('\n'):
        if length(line) > limit:
            raise ValueError(f'{name}: a line is longer than the limit of {limit} characters: {line}')
        if length(posts[-1] + '\n' + line) > limit:
            posts.append('')
        posts[-1] = (posts[-1] + '\n' + line).lstrip('\n')
    return [post.strip() for post in posts]


def main():
    parser = argparse.ArgumentParser(description='Generate social media posts for a release.')
    parser.add_argument('release', nargs='?', help='number or (part of the) title; asked if omitted')
    parser.add_argument('-p', '--platform', choices=[*PLATFORMS, 'all'], help='asked if omitted and no release is given, otherwise all')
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
        platforms = find_platforms(args.platform or 'all')
    else:
        print_releases(releases, sys.stderr)
        release = ask('Release: ', lambda query: find_release(releases, query))
        if args.platform:
            platforms = find_platforms(args.platform)
        else:
            info()
            for number, (name, _, _) in enumerate(PLATFORMS.values(), 1):
                info(f'{number:3}. {name}')
            platforms = ask('Platform [all]: ', find_platforms)

    for platform in platforms:
        name, limit, length = PLATFORMS[platform]
        posts = create_posts(release, platform, args.text, [] if args.no_hashtags else HASHTAGS)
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
