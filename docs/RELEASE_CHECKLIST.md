# Release checklist (security gate)

Nothing goes public (repo, image, package, Action, post) until every item is checked. ⛔ marks an item only the
human can do. Scan reports are in `results/security/`, and each one stores counts and locations, never a matched
secret.

## 1. Secrets
- [x] gitleaks over the full history of every branch of the private repo: 0 findings
      (`results/security/scan_private_repo.json`, gitleaks 8.30.1, 117 commits).
- [x] TruffleHog over the full history, with `--no-verification` so that nothing is sent anywhere: 0 findings
      (same file, TruffleHog 3.100.2).
- [x] Pattern grep of the private repo's files. Every hit is something public or not secret: a distro's public
      image-owner ID, a session UUID, version numbers, a private VPC range, the instance-metadata address, and NVD's
      public email. They are all in files the export leaves out.
- [x] The export, `scripts/export_public.py`, scanned with `--public` and the human's names and emails as private
      patterns (kept outside the repo): **0 findings** (`results/security/scan_export.json`).
- [ ] Re-run both scans on the final export, right before the first public commit.
- [ ] The toolchain image: Trivy secret scan, TruffleHog, sensitive paths, and a grep of its history and config.
      All of these run automatically in `.github/workflows/toolchain-image.yml`, on its first run.
- [ ] ⛔ Any finding: stop, and treat the credential as exposed (rotate it), even if it was only in the private repo.

## 2. Clean export
- [x] Allowlist export with no history (`scripts/export_public.py --out DIR`, manifest
      `results/security/export_manifest.json`). It leaves out the host setup, logs, sandbox-user setup, internal
      notes, agent transcripts, `third_party/` and `build/`.
- [x] Scrubbing: absolute paths become repo-relative, user and host names are removed, and the kernel's provider
      flavor is removed. The gate writes scrubbed receipts itself.
- [ ] ⛔ Create the public repo from the export with one fresh commit, under the GitHub noreply identity only. Don't
      make the private repo public.
- [x] Replace `<owner>` in the docs and `@OWNER` in `.github/CODEOWNERS` with the publishing account (mysticriverx, human 2026-12-20).

## 3. Employer and personal exposure
- [x] The exported text doesn't mention the cloud provider. The methodology says "a 32-vCPU x86-64 Linux machine".
- [x] No government, defense or classified examples.
- [ ] ⛔ Check the employer's outside-activity, open-source and social-media policies, and get approval first if
      they require it.

## 4. Legal and reputational
- [x] LICENSE (Apache-2.0) and NOTICE: Rattle's notice is kept in the image, and no LZ4 code is copied.
- [x] "Not affiliated with or endorsed by Anthropic or the LZ4 project" in README and NOTICE.
- [x] Every number cites a results file (`scripts/check_content.py`), and the limits are in README and
      `docs/THREAT_MODEL.md`.
- [x] Red-team disclosure: 4 got through (no wrong outputs), what was closed, what is open, and the models used.
- [ ] ⛔ Read the red-team prompt (`agents/redteam.md`), and confirm it attacks only this gate.

## 5. Repo and package hardening (before announcing) ⛔
- [ ] 2FA on GitHub, PyPI and X. Secret scanning, push protection and private vulnerability reporting on.
- [ ] Branch protection on `main`: PRs required, no force pushes, CODEOWNERS review.
- [ ] Actions: default `GITHUB_TOKEN` read-only; approval required for first-time contributors; no self-hosted
      runners.
- [ ] Environments `ghcr-publish` and `pypi` with required reviewers. PyPI trusted publishing for
      `maracas-gate`, with no API tokens.
- [ ] ⛔ First image publish: run `toolchain-image` with publish=true, review its scan reports, and approve.
- [ ] The Action on a test PR in a **private** test repo: one accept, one reject, receipts in the summary.

## 6. Build host cleanup ⛔
- [ ] Pull what's needed, then tear the build host down with its own lifecycle script.
- [ ] Revoke the Claude login session used on the host, and any repo-scoped token placed there.
- [ ] Confirm in the provider's console that no instance, volume, snapshot, image or security group is left.

## Sign-off
- [ ] ⛔ The human, with date.
