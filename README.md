# Arctic Music Project Website

<a href="https://juzzlin.github.io/ArcticMusicProject/index.html">https://juzzlin.github.io/ArcticMusicProject/index.html</a>


## Social media posts

`./create-post.py` generates a post for a release in `BiisienLinkit.txt`. It asks for the release, the links to include (listed in the post in the order they are selected) and the platform (X, Bluesky, Mastodon, Facebook, Instagram), or they can be given directly:

    ./create-post.py hypothermia --links spotify,bandcamp -p bluesky

If everything doesn't fit in one post, the text is split into a thread. The hashtags are always kept, in the first post. See `--help` for more options.
