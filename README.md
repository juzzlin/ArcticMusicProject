# Arctic Music Project Website

<a href="https://juzzlin.github.io/ArcticMusicProject/index.html">https://juzzlin.github.io/ArcticMusicProject/index.html</a>


## Social media posts

`./create-post.py` generates a post with all the links of a release in `BiisienLinkit.txt`. It asks for the release and the platform (X, Bluesky, Mastodon, Facebook, Instagram), or they can be given directly:

    ./create-post.py hypothermia -p bluesky

If the links don't fit in one post, the text is split into a thread. See `--help` for more options.
