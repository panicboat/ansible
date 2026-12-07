import os

# Fixture commits must not run the developer's global git hooks, such as a commit-msg hook that requires a signoff.
os.environ["GIT_CONFIG_GLOBAL"] = os.devnull
