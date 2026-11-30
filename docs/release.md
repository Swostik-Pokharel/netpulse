# Releasing netpulse

Checks first, then the release. Every step after "checks" is visible to other people, so do them on purpose.

## 1. Checks (automatic)
- `scripts/check.sh` passes locally: unit tests, sdist + wheel build, install into an empty venv, run `netpulse`.
- The **checks** workflow is green on `main`: the same script on Ubuntu (Python 3.9 and 3.13) and macOS (3.13).

## 2. Version
- Bump `__version__` in `netpulse/__init__.py`; move "unreleased" in `CHANGELOG.md` to the date.

## 3. Tag + GitHub release
- `git tag v0.1.0 && git push origin v0.1.0`, then make a GitHub release from the tag.
- GitHub serves a fixed tarball: `https://github.com/Swostik-Pokharel/netpulse/archive/refs/tags/v0.1.0.tar.gz`.
- The repo must be **public** for Homebrew to download it.

## 4. Homebrew tap
- A repo named `homebrew-tap` with `Formula/netpulse.rb`: the tarball URL, its `sha256`
  (`curl -sL <url> | shasum -a 256`), `depends_on "python@3.13"`, install into a virtualenv, `test do` runs `netpulse -V`.
- Test: `brew install --build-from-source Swostik-Pokharel/tap/netpulse && brew test netpulse`.
- Users then: `brew install swostik-pokharel/tap/netpulse`.
