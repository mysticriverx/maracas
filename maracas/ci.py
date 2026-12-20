"""`maracas ci install`: write CI files that run the gate on every change and a large diff nightly. It writes files in the
working tree for you to review and commit; it never commits, pushes or changes CI settings.

GitHub: .github/workflows/maracas.yml (pull_request: `maracas check`, which runs the proof and, from [evidence], the CI diff),
.github/workflows/maracas-nightly.yml (schedule: `maracas diff --nightly`), .github/CODEOWNERS (the human-owned files).
GitLab: .gitlab/maracas.gitlab-ci.yml (merge requests and schedules), to `include:` from your .gitlab-ci.yml.
Placeholders to fill: GATE_SHA (a full commit sha of Maracas), and the
toolchain image digest (a repository variable), and the CODEOWNERS handle (--owner). docs/PORTING.md, docs/THREAT_MODEL.md."""
import os

GH_GATE = """# Maracas proof gate (docs/PORTING.md). pull_request only: never pull_request_target, no secrets, read-only token.
name: maracas
on:
  pull_request:
permissions:
  contents: read
jobs:
  gate:
    runs-on: ubuntu-latest
    timeout-minutes: 120
    steps:
      # Pin the gate by full commit sha, so a pull request can't change the gate that judges it.
      - uses: mysticriverx/maracas@GATE_SHA
        with:
          toolchain-image: ${{ vars.MARACAS_TOOLCHAIN_IMAGE }}   # NAME@sha256:<digest>; a tag is refused
"""
GH_NIGHTLY = """# Nightly `maracas diff` with the large budget ([diff] nightly_inputs), on the default branch. No secrets, read-only token.
name: maracas-nightly
on:
  schedule:
    - cron: "17 3 * * *"
  workflow_dispatch:
permissions:
  contents: read
jobs:
  diff:
    runs-on: ubuntu-latest
    timeout-minutes: 300
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - name: Build the proved driver and diff it against the original
        env:
          IMAGE: ${{ vars.MARACAS_TOOLCHAIN_IMAGE }}
        run: |
          docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD:/work" -w /work -e HOME=/tmp "$IMAGE" bash -c '
            set -e
            [ -e third_party ] || ln -s /opt/toolchain third_party
            python3 -m pip install -q --user "git+https://github.com/mysticriverx/maracas@GATE_SHA" 2>/dev/null || true
            python3 -m maracas diff --nightly --label nightly --out .maracas/diff/nightly.json'
      - uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        if: always()
        with:
          name: maracas-nightly-diff
          path: .maracas/diff/
"""
GH_OWNERS = """# The human-owned parts of the Maracas setup: the contract, the gate config, the decisions and the diff driver.
/spec/                 OWNER_HANDLE
/maracas.toml          OWNER_HANDLE
/.maracas/decisions/   OWNER_HANDLE
/driver/               OWNER_HANDLE
/MODULE.bazel          OWNER_HANDLE
"""
GITLAB = """# Maracas for GitLab (docs/PORTING.md): include this file from .gitlab-ci.yml
#   include: { local: .gitlab/maracas.gitlab-ci.yml }
# Set the CI/CD variable MARACAS_TOOLCHAIN_IMAGE to the toolchain image pinned by digest (NAME@sha256:...).
# Merge requests from forks: GitLab runs their pipelines in the fork by default; keep it that way, and never give these jobs
# protected variables. The gate reads its config, lock and harness from the target branch (the base), not from the MR.
.maracas:
  image: $MARACAS_TOOLCHAIN_IMAGE
  variables:
    GIT_DEPTH: "0"
  before_script:
    - '[ -e third_party ] || ln -s /opt/toolchain third_party'
    - python3 -m pip install -q --user "git+https://github.com/mysticriverx/maracas@GATE_SHA"

maracas-gate:
  extends: .maracas
  rules:
    - if: $CI_PIPELINE_SOURCE == "merge_request_event"
  script:
    - python3 -m maracas check "$CI_COMMIT_SHA" --base "$CI_MERGE_REQUEST_DIFF_BASE_SHA" --receipts .maracas/receipts --id "mr-$CI_MERGE_REQUEST_IID"
  artifacts:
    when: always
    paths: [.maracas/receipts/]

maracas-nightly-diff:
  extends: .maracas
  rules:
    - if: $CI_PIPELINE_SOURCE == "schedule"
  timeout: 5h
  script:
    - python3 -m maracas diff --nightly --label nightly --out .maracas/diff/nightly.json
  artifacts:
    when: always
    paths: [.maracas/diff/]
"""


def install(root, github=True, gitlab=True, nightly=True, owner="@OWNER", dry=False, force=False):
    files = {}
    if github:
        files[".github/workflows/maracas.yml"] = GH_GATE
        handle = owner if owner.startswith("@") or "@" in owner else "@" + owner   # GitHub needs @user, @org/team or an email
        files[".github/CODEOWNERS"] = GH_OWNERS.replace("OWNER_HANDLE", handle)
        if nightly:
            files[".github/workflows/maracas-nightly.yml"] = GH_NIGHTLY
    if gitlab:
        text = GITLAB
        if not nightly:
            text = text[: text.index("maracas-nightly-diff:")]
        files[".gitlab/maracas.gitlab-ci.yml"] = text
    written = []
    for rel, text in files.items():
        p = os.path.join(root, rel)
        if dry:
            print(f"--- {rel}\n{text}")
            continue
        if os.path.exists(p) and not force and open(p).read() != text:
            p += ".maracas-proposed"
            rel += ".maracas-proposed"
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w").write(text)
        written.append(rel)
    return written


def main(argv=None):
    import argparse
    from .gate import repo_root
    ap = argparse.ArgumentParser(prog="maracas ci install", description=__doc__.split("\n\n")[0])
    ap.add_argument("action", choices=["install"])
    ap.add_argument("--github", action="store_true")
    ap.add_argument("--gitlab", action="store_true")
    ap.add_argument("--no-nightly", action="store_true")
    ap.add_argument("--owner", default="@OWNER", help="CODEOWNERS handle for the human-owned files")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="overwrite existing files (default: write NAME.maracas-proposed)")
    a = ap.parse_args(argv)
    both = not (a.github or a.gitlab)
    w = install(repo_root(), github=a.github or both, gitlab=a.gitlab or both, nightly=not a.no_nightly, owner=a.owner,
                dry=a.dry_run, force=a.force)
    for f in w:
        print(f"wrote {f}")
    if w:
        print("Review, fill GATE_SHA and the CODEOWNERS handle, set MARACAS_TOOLCHAIN_IMAGE, and commit. Nothing was committed or pushed.")
    return 0
