"""The version and where things come from.

The release workflow rewrites __version__ from the git tag, so to ship a
new launcher you only create a tag such as v1.1.0.
"""

__version__ = "1.0.0"

# GitHub "owner/name" that holds the launcher's own Releases.
REPO = "Wasabi1113/OspreyLauncher"

# The launcher only installs programs from these GitHub owners. A catalog
# entry that points anywhere else is ignored.
ALLOWED_OWNERS = ("Wasabi1113",)

# The list of programs. It is read from here so new programs can appear in
# the library without anyone updating the launcher.
CATALOG_URL = "https://raw.githubusercontent.com/Wasabi1113/OspreyLauncher/main/catalog.json"
