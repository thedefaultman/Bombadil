# Releases: the signed repository and the install image

> **Status:** Built, and run on GitHub: the first build of `main` was published to `testing` and moved to `stable` on 2026-12-25. The first install image, `image-2026.12.25-828`, was published from `main` the same day. On `main`: the signed repository (every package and both databases carry a detached signature, and a computer requires them), the package `bombadil-keyring` that carries the key, the release key's two parts (a master key that stays with the owner and a signing subkey that CI holds), the two channels `testing` and `stable` as GitHub releases, the workflow that builds, signs and publishes each merge to `testing`, the rule and the workflow that move a build to `stable`, the `bombadil-channel` command, and the workflow that builds the install image, tests it in virtual machines and publishes it. Updates as a turn in the pill are built ([updates](updates.md)) and do not say which channel they read. Not built: a signature check of the image by the installer itself, and protection against a repository that serves an older signed build (see [known gaps](#known-gaps)).  
> **Code:** `scripts/build-package.sh`, `scripts/build-iso.sh`, `scripts/build-in-container.sh`, `scripts/release/` (`make-signing-key.sh`, `export-signing-secret.sh`, `dev-key.sh`, `verify-repo.sh`, `key-status.sh`, `ci-signing-key.sh`, `fetch-published.sh`, `publish.sh`, `channels.py`), `packaging/bombadil-keyring/` (`PKGBUILD`, `bombadil-keyring.install`, `signing-key.asc`, `VERSION`, `revoked`), `packaging/bombadil/root/etc/pacman.d/bombadil.conf`, `packaging/bombadil/root/etc/pacman.d/bombadil-channel`, `packaging/bombadil/root/usr/bin/bombadil-channel`, `.github/workflows/packages.yml`, `.github/workflows/promote.yml`, `.github/workflows/image.yml`, `tests/repo/e2e.sh`, `tests/repo/run.sh`, `tests/test_channels.py`, `tests/test_publish.py`, `tests/test_release.py`  
> **Design:** [Bombadil, installed, piece 6](../design/installed-os-brief.md#after-these-in-order); decisions [D-1137](../decisions/installed-os-and-updates.md#d-1137), [D-1163](../decisions/installed-os-and-updates.md#d-1163), [D-1199](../decisions/installed-os-and-updates.md#d-1199), [D-1202](../decisions/installed-os-and-updates.md#d-1202) and [D-1219](../decisions/installed-os-and-updates.md#d-1219)  
> **Verified:** against the branch that made it. Real pacman 7 in an Arch container ran `tests/repo/e2e.sh` (37 checks: a signed update installs, seven kinds of changed or foreign update are refused with the installed package untouched, a computer with no server falls back to the signed copy on the disk, a new key arrives in a release the old key signed, and a revoked key is refused). The Packages workflow ran on GitHub's runners: the tests, a build signed with the owner's real signing subkey, and the check that the repository's public key verifies what the secret signs. The Image workflow ran there too, and its first publish ran on 2026-12-25 from `main`: the test image booted in all five VM modes (`live`, `install`, `install-encrypted`, `update`, `recover`) with a signed repository and the signed update taken by the real `pacman` inside the guest, and the release image was signed with the real subkey and published as `image-2026.12.25-828` (two parts, 3.4 GiB). Its files were downloaded over HTTPS and checked by hand: the signature verifies against the committed public key, the parts join to the checksummed image, and the key in the release is the committed one. Four independent readers then went through the signing, the workflows, the update path and this page, and a second reader tried to refute each of their findings; the ones that held are fixed and are the reason several rules below are as strict as they are. The pretend GitHub in `tests/test_publish.py` follows the rules of `gh` that matter here; what only the real GitHub shows (asset names, limits) was read from its documentation and then seen in the first publish. That ran on 2026-12-25 from `main`: the `testing` release holds the signed packages and databases, `promote.yml` moved the build to `stable`, and what both hold was downloaded over HTTPS and passes `verify-repo.sh` against the committed key. `export-signing-secret.sh` was run with real GnuPG in the tests and by hand through a pseudo-terminal, not on Windows. Not run for this page: a real `pacman -Syu` on an installed machine from a published channel on GitHub, and the Mermaid diagrams.

An update only means something if the machine can tell that it is Bombadil's. This page is how Bombadil's packages reach an installed computer through the same `pacman -Syu` as everything else, how the computer knows who made them, how a build moves from "every merge" to "everyone", and how the install image is made so that the first computer it installs can already do all of that. [Installed OS, Packages and updates](installed-os.md#packages-and-updates) says what a package holds and how a file reaches a machine; this page is what is above that: where the package comes from, and why to believe it.

```mermaid
flowchart LR
    merge["a merge to main"] --> tests["tests<br/>pytest, real pacman"]
    tests --> build["build and sign<br/>bombadil + bombadil-keyring"]
    build --> testing[("testing<br/>every merge")]
    testing -->|"three days, nothing reverted<br/>(or the owner says now)"| stable[("stable<br/>everyone")]
    stable --> pc["an installed computer<br/>pacman -Syu"]
    testing -.->|"bombadil-channel testing"| pc
    key["the signing subkey<br/>a GitHub secret"] -.->|signs| build
    master["the master key<br/>the owner's, offline"] -.->|certifies| key
    pc -.->|"trusts the master key<br/>(bombadil-keyring)"| master
    image["the install image<br/>built and tested in VMs"] -->|"first install"| pc
```

## The shape of it

- **A repository is a folder of files that pacman reads.** Bombadil's is two packages, `bombadil` and `bombadil-keyring`, and two databases, `bombadil.db` and `bombadil.files`, each with a detached signature (`.sig`) next to it.
- **A channel is that folder, kept in a GitHub release.** Two releases are the folders computers read, `testing` and `stable`. A release is a good place for it: nothing to run, no server to pay for, and a download address that is the same for everyone. What GitHub holds is not trusted: every file is signed, and the computer checks the signature.
- **The computer believes a signature only from a key it was given.** The key arrives in `bombadil-keyring`, which the image installs and which `bombadil` depends on, so every Bombadil computer has it before it ever asks the internet for anything.
- **The key is in two parts.** A master key can only say which subkeys are Bombadil's; it stays with the owner, on their own computer and in an encrypted backup, and it is never in CI. A signing subkey does the signing, expires after two years, and is the only part CI holds. Computers trust the master key, so they trust what any current subkey of it signs, and a leaked subkey can be replaced without every computer being told a new key by hand.
- **Every build is signed**, and there is no way to build an unsigned one. A build that is not a release (a test image, the laptop VM, a fork's first build) is signed with a development key made on the first run, and the keyring in it holds that key and no other. A release is signed with the release key, or it does not build.

## Where things are

| What | Where |
|---|---|
| Making the key, once, by the owner | `scripts/release/make-signing-key.sh` |
| Making the secret of CI again, from the backup of the master key | `scripts/release/export-signing-secret.sh` |
| The public key the release keyring holds, and the version that pins it | `packaging/bombadil-keyring/signing-key.asc` and `VERSION` |
| Keys that must stop being trusted | `packaging/bombadil-keyring/revoked` |
| The keyring package | `packaging/bombadil-keyring/PKGBUILD` and `bombadil-keyring.install` |
| Building and signing both packages | `scripts/build-package.sh` (and `scripts/build-in-container.sh` for a container) |
| The development key, for builds that are not releases | `scripts/release/dev-key.sh`, in `out/dev-signing` |
| Checking a folder the way a computer will | `scripts/release/verify-repo.sh` |
| How long the signing key still works | `scripts/release/key-status.sh` |
| Putting a build in a channel, and moving one to stable | `scripts/release/publish.sh` |
| What a channel remembers, and the rule that picks the build for stable | `scripts/release/channels.py` |
| What a computer is told | `/etc/pacman.d/bombadil.conf` (the package's), `/etc/pacman.d/bombadil-channel` (the person's), `bombadil-channel` |
| The workflows | `.github/workflows/packages.yml`, `promote.yml` and `image.yml` |
| A real pacman test of all of it | `tests/repo/e2e.sh`, started by `tests/repo/run.sh` |

## The key

`scripts/release/make-signing-key.sh` is run once, by the owner, on their own computer with GnuPG 2.2 or newer (Linux, macOS, or WSL on Windows; Git Bash and a Windows drive cannot keep a folder private, and the script says so and stops before it asks for anything). It makes:

- a master key, `ed25519`, that can only certify, and never expires;
- a signing subkey, `ed25519`, that expires after two years (`BOMBADIL_KEY_SUBKEY_LIFE`);
- in a folder only the owner can read: `bombadil-signing-public.asc` (the public key, safe to share), `github-secret-BOMBADIL_SIGNING_KEY.txt` (one line: the secret part of the signing subkey, in base64, and not the master key), `master-key-backup.asc.gpg` (the master key, locked with a passphrase the owner types), and `fingerprint.txt`.

It makes the secrets in a folder that is gone when it ends, in a GnuPG home of its own, so the keys the owner already has are not read or touched, and before it ends it does what CI will do: it imports the one line into a fresh home, checks that only a stub of the master key is there, signs with it and verifies with the public key. The owner then:

1. puts the one line in the repository's Actions secrets as `BOMBADIL_SIGNING_KEY` and deletes the file;
2. gives the public key to the repository (`packaging/bombadil-keyring/signing-key.asc`, with a new `VERSION`);
3. keeps the backup and its passphrase apart, off the computer's main disk. Without the master key nobody can extend or replace the subkey; with it, nothing is lost.

The secret never passes through anyone else's hands, and no tool of this repository can read or set it.

### What a computer holds

`bombadil-keyring` installs three files in `/usr/share/pacman/keyrings`, which is where `pacman-key --populate` looks: `bombadil.gpg` (the public key), `bombadil-trusted` (one line, `FINGERPRINT:4:`: GnuPG's marginal owner trust, which `pacman-key --populate` turns into a valid key by signing it locally, as it does for Arch's own keys), and `bombadil-revoked` (the fingerprints that must be refused). The package's scriptlet runs `pacman-key --populate bombadil` after an install or an upgrade, when pacman's keyring exists, and never fails the transaction. The stick's `pacman-init.service` and the installer's chroot both run a bare `pacman-key --populate`, which loads every keyring in that folder, so a machine has the key before its first `pacman -Syu`.

`bombadil-revoked` is read by `pacman-key` line by line and with no comment skipping, so the build writes only 40-digit fingerprints into it; the comments live in `packaging/bombadil-keyring/revoked`.

A keyring's version is the day (`YYYYMMDD`) and follows what it holds: a computer takes a keyring only when its version is higher. `packaging/bombadil-keyring/VERSION` holds the version and the `sha256` of `signing-key.asc` followed by `revoked`. A release build stops if the key file or the list changed and `VERSION` did not (and if `VERSION` is missing or is not the two lines `version=YYYYMMDD` and `sha256=…`). And a keyring that is already published under a version is never replaced by another one of the same version: the build compares the published package's key and lists with the tree's and stops with a message that says to give `VERSION` a later day, because a computer would not take it otherwise.

### When the key changes

Four things can happen, and each has a path that works with how pacman verifies:

- **The subkey nears its end.** A subkey that has expired makes every signature it ever made fail, the old ones too, and a new keyring that would fix it cannot be installed because it is signed by the same expired subkey. So the end has to be dealt with before it comes. `key-status.sh` reads the public key: more than 120 days left is quiet, fewer is a warning in every Packages run, fewer than 30 stops a release. The owner extends the subkey with the master key (`gpg --decrypt master-key-backup.asc.gpg | gpg --import`, which asks for the backup's passphrase, then `gpg --edit-key FINGERPRINT`, `key 1`, `expire`), exports the public key, replaces `signing-key.asc`, sets a new `VERSION`, **exports the subkey's secret again** (`gpg --export-secret-subkeys FINGERPRINT | base64 -w0`) **and replaces the secret `BOMBADIL_SIGNING_KEY` with it**, deletes that file, and merges. The secret holds its own copy of the subkey and its end date, so the old secret would stop signing on the old date while `key-status.sh`, which reads the public key, said all was well; `ci-signing-key.sh` compares the two and stops the release with a message that says to replace the secret. The next release carries the longer-lived key, and every computer that updates before the old end has it. A computer that was off for the whole remaining time needs the new keyring by hand or a new image.
- **The subkey leaks.** It is replaced in two steps, because a release is checked, at the build and again at the publish, against the public key file it ships, and a release cannot be signed by a subkey that the file it carries already revokes (tried with real GnuPG: `verify-repo.sh` reports `KEY EXPIRED OR REVOKED`). Computers hold the old public key and believe the old subkey, so the new subkey can reach them only in a release the old subkey signs. **Step one:** the owner adds a new subkey to the master key, exports the public key (which now lists both subkeys), replaces `signing-key.asc`, gives `VERSION` today's day, and merges; the release is signed by the old subkey, which the secret still holds, and carries the keyring that lists both. **Step two,** once computers have updated (stable's three days, or the owner's own call), the owner puts the new subkey's secret in `BOMBADIL_SIGNING_KEY` (the new subkey only: `gpg --export-secret-subkeys NEWSUBKEYID! | base64 -w0`), revokes the old subkey with the master key, exports the public key again, replaces `signing-key.asc`, moves `VERSION`, and merges; that release is signed by the new subkey, which every computer that took step one already believes, and the keyring in it refuses the old one. Between the two steps whoever holds the leaked subkey could sign a package a computer accepts, but only if they can also put it where the computer reads (the repository's releases): the key alone is not a way in, and the window is as short as the owner makes it. `tests/test_release.py` runs both steps with real GnuPG. A computer that stays off from before step one until after step two cannot verify step two (it has never heard of the new subkey) and needs the new keyring by hand or a new image, as with an expired subkey; and since stable's database lists one build, the build of step one is stable's head until the next promotion, which is why step two waits for it.
- **A key must stop being trusted altogether** (a master key that leaked, or one replaced on purpose): its fingerprint goes into `revoked` and the keyring's `VERSION` moves. A key in the revoked list is refused even though an older keyring trusted it (tested: a release signed by it is refused after the keyring that revokes it is installed).
- **A computer gets a release signed by a key it has never heard of.** pacman verifies every package of a transaction before it installs any, so it refuses the whole transaction, including the keyring that would have brought the key. The new key must ride a release the old key signed. The real-pacman test builds exactly this: a release signed by an unknown key is refused, then the same key arrives in a release the old key signs and the one after it, signed by the new key, installs.

## The packages

`scripts/build-package.sh REPO_DIR` builds both packages into a repository folder, signs each package (`gpg --detach-sign`, a `.sig` next to the file, which is what pacman reads), makes the two databases with `repo-add --sign`, and then runs `verify-repo.sh` on the result before it says it is done. Which key signs, and which key the keyring holds, depends on what the build is.

| The build | Signs with | The keyring holds | Needs |
|---|---|---|---|
| **A release** (`BOMBADIL_RELEASE` set, by the Packages and Image workflows) | the release key: `BOMBADIL_SIGN_KEY` (the master key's fingerprint), whose signing subkey's secret is in `BOMBADIL_GNUPGHOME` | `packaging/bombadil-keyring/signing-key.asc` | `BOMBADIL_RELEASES_URL` (https, no trailing slash); a `VERSION` that matches the key file; no `BOMBADIL_DEV_SERVER`. It does not fall back to anything. |
| **Anything else** (a test image, the laptop VM, a fork's first build) | the development key in `out/dev-signing`, made on the first run by `dev-key.sh` and reused | that key's public part | nothing |

An image made with the development key trusts that key and no other, and takes updates only from a build signed with it, which is what the test VMs and the laptop VM do: `MODE=update` and `wsl-vm.sh update` build the newer package into the same `out/dev-signing`. A release image never trusts a development key, and `build-iso.sh` refuses to build a release with the test boot entries.

**A published file never changes under its name.** A channel's database holds the checksum of each package file, so a file that is replaced under the same name would break every computer that read the older database. The keyring is rebuilt by every build, with other bytes, so a build can be given a folder of what is already published (`BOMBADIL_REUSE_DIR`): a package it would make again under the same name is taken from there, signature too, and the publish step stops with a message if it meets a file of the same name with other contents.

### What `build-iso.sh` checks

After `mkarchiso` it reads the image tree back, as it already did for the package, and fails with a message that names what is wrong unless: the keyring's three files are in the image; the keys in `bombadil-trusted` are exactly the keys the keyring holds and the key that signed the build is one of them; `/etc/pacman.d/bombadil.conf` says `SigLevel = Required DatabaseRequired` and includes the channel file; and the signed copy of the repository on the image (`/var/lib/bombadil/repo`) verifies with `verify-repo.sh`. For a release it also demands that the channel file names `RELEASES_URL/stable` and that the keyring is the committed `signing-key.asc`.

## What a computer is told

`/etc/pacman.conf` has a `[bombadil]` section above `[core]` (migrate step 001) that includes `/etc/pacman.d/bombadil.conf`. That file belongs to the package and a later release can change it:

```
SigLevel = Required DatabaseRequired
Include = /etc/pacman.d/bombadil-channel
Server = file:///var/lib/bombadil/repo
```

- **`SigLevel = Required DatabaseRequired`**: pacman refuses a package or a database that has no good signature from a key its keyring trusts. A `SigLevel` in an included file applies to the section that includes it (tested with real pacman).
- **The channel file, `/etc/pacman.d/bombadil-channel`**, is the person's (it is in the package's `backup=` list, so an update that changes it keeps their edits and leaves a `.pacnew`). It holds one line, `Server = https://github.com/OWNER/REPO/releases/download/stable`, with the address of the repository the image was built from. A build with no `BOMBADIL_RELEASES_URL` names no server on the internet and comments the line out.
- **`file:///var/lib/bombadil/repo`** is a signed copy of the repository the image was built from, on every image. It needs no network. Pacman tries servers in order, so the internet is read first and the copy is used when the first server cannot be reached (no network, no route, a refused connection): that update goes on and installs nothing newer than the copy holds (tested). **It is not a second chance after an HTTP error.** When the first server answers with an error (404, 403 or 5xx) and the computer's own database is not older than the copy, a plain `pacman -Syu` reports the error of both servers and stops, for every repository, until the server answers again (seen with real pacman 7 in the reviews, and written down by `tests/repo/e2e.sh` as a note). That is the same as one Arch mirror being down; it is why the image workflow will not publish before the `stable` channel holds a build (a computer installed from the image would meet that 404 at its second update). The copy is older than anything on the internet, and pacman does not downgrade an installed package, so it never replaces a newer one.
- **A test build** (`BOMBADIL_DEV_SERVER`) also lists the VM's host (`http://10.0.2.2:8123`) first. A release never does.

**`bombadil-channel`** reads or changes which channel the computer follows: `bombadil-channel` prints `stable`, `testing` or `custom (ADDRESS)` (and a sentence when the build names no server); `sudo bombadil-channel testing` rewrites the last word of the first `Server` line and removes the downloaded database, because pacman asks for a database only when it is newer than the one it has, and a database from another channel is not. It refuses a line that is not a Bombadil channel, and a file that is not there.

## The channels

| Channel | Gets | Who follows it | The release |
|---|---|---|---|
| `testing` | every merge to `main` that passes the tests | the owner, and anyone who runs `bombadil-channel testing` | tag `testing` |
| `stable` | the newest testing build that has been there for **three days** with nothing reverted since ([D-1219](../decisions/installed-os-and-updates.md#d-1219)), or a build the owner names | every computer by default | tag `stable` |

Both are releases of the repository itself, and neither is marked "latest", so the repository's Releases page still shows the install image as the latest (`testing` is also marked a pre-release). A computer reads `https://github.com/OWNER/REPO/releases/download/TAG/` (the repository's own name; nothing in the repository names an account).

### What a channel holds

Next to the packages of the builds it keeps (the newest five; `testing` also keeps the newest build that is old enough to promote, however many came after it, so the three-day rule always has a build to pick), a channel holds:

- `bombadil.db`, `bombadil.db.sig`, `bombadil.files` and `bombadil.files.sig`: the databases a computer reads, as real files, because a release has no links;
- for each build, its own databases under the build's name (`repo-ID.db.tar.zst` and so on, with signatures), so a build can go to stable after a newer one has replaced it as testing's current database;
- `builds.json`, which says which builds the channel has had, newest first: the id (`2026.12.25-131`, which is the package's version and release, and the release number counts the commits of `main`, so the ids order the same as the commits), the full commit, the time it was published, the two package names and for stable the time it was promoted.

### Publishing a build

```mermaid
sequenceDiagram
    participant W as Packages workflow
    participant B as build job (has the key)
    participant P as publish job (can write releases)
    participant R as the testing release
    W->>B: tests pass
    B->>B: import the secret, check it is the repository's key and signs
    B->>R: read what is published (to keep it as it is)
    B->>B: build and sign, verify-repo.sh
    B->>P: the repository folder, as an artifact
    P->>P: verify-repo.sh again
    P->>R: packages and per-build databases (new names only)
    P->>R: bombadil.db and bombadil.files, with signatures (replace)
    P->>R: builds.json, then delete what no kept build uses
```

`.github/workflows/packages.yml` runs on every pull request, every push to `main`, and by hand. The tests job runs the packaging and release tests as root, as in the container they were written in, `tests/repo/run.sh` (real pacman, a throwaway Arch container) and `check_docs.py`. The whole test suite runs beside it and does not stop a build yet. The build job holds the key and cannot write to releases; the publish job can write to releases and holds no key, so a mistake or a compromise in one does not give the other's power. Only a run of `main` is a release: it takes the GitHub environment `release` and imports the key with `scripts/release/ci-signing-key.sh`, which stops before anything is signed unless the secret is the signing subkey (not the master key) of a key in `signing-key.asc`, has not ended and does not end before the date the public file says, and signs something the public key verifies. Every other run (a pull request, another branch, a fork with no key) builds with the development key and publishes nothing, and says so in a notice. The packages that `testing` already holds are fetched first (`scripts/release/fetch-published.sh`, which fails on any error but a channel that does not exist yet) so that a build keeps them as they are.

`publish.sh` puts files in this order, which is what keeps computers working while it runs: the packages and the per-build databases first (a name that is already there has to be the same bytes, or the publish stops); then `bombadil.db` and `bombadil.files` with their signatures, which is the moment the channel moves; then `builds.json`; last, the files no kept build uses any more are deleted. A computer that reads between the database and its signature sees a signature that does not match, refuses it, and tries again at its next update, having installed nothing. A build older than the channel's newest, which can happen when two merges build at once, publishes nothing, and publishes run one at a time (the `publish-packages` concurrency group). A run that is made again for a build that `builds.json` already names publishes nothing (it only checks that the two packages are the files that were published, because `repo-add` makes databases of other bytes every time). **A channel's `builds.json` is read before anything changes, and a read that fails stops the run:** whether the channel has one is decided from the release's list of files, never from a failed download (a download is tried three times), and a `builds.json` that cannot be read is an error and not "a later build is already there" (`channels.py` answers 1 for that and 2 for an error). Otherwise one bad answer from GitHub would make a channel forget its builds, or go back.

### Moving a build to stable

`.github/workflows/promote.yml` runs every day at 06:17 UTC and by hand, from `main` only. It reads both channels' `builds.json` (`publish.sh builds`, with the strict read above), and `channels.py choose` picks the newest testing build that is newer than the one in stable, has been in testing for three days, and carries no commit that a later commit on `main` reverted (a commit whose message says `This reverts commit …` for a commit the build carries on top of what stable has). The build goes on only when one is picked. `publish.sh promote` then copies that build's own files from testing (it does not rebuild or re-sign anything: stable holds the very bytes testing held), checks every signature with the repository's key, and moves the channel.

**The first build in stable, and any build the rule would not pick, are the owner's call.** The schedule never makes the first one. The owner runs the workflow by hand and either names a build (`2026.12.25-131`) or says `newest`; it goes, and it still cannot go backwards. A build that was asked for and is not promoted (a typo, a build testing has since pruned, one that stable already has) is a red run with the reason, and "nothing to promote" under the rule is a green one.

## The install image

`.github/workflows/image.yml` builds the image twice and publishes the second:

- **The test image**, built with `BOMBADIL_TEST_ENTRIES=1` and the development key: the boot entries the virtual machines use, and a key that exists only in that run. It is booted under KVM in the modes of `scripts/test-vm.sh` (`live`, `install`, `install-encrypted`, which also adds NVIDIA's driver from the stick, `update` and `recover`, which breaks the installed desktop and watches it [go back](recovery.md)), which is how a change to the installer, the smoke test or the package is shown to work in a real boot. An image is published only when all of them passed. It is never published.
- **The release image**, built as a release in two steps, so that the key is never in the container that installs npm packages as root: the packages are built and signed first (`scripts/build-in-container.sh package`, with the key's folder mounted), taking the packages of the commit that `testing` already holds as they are published, so the package on the image is the very file computers get (the workflow says so when `testing` holds no build of the commit); then the image is built from them in a container with no key (`BOMBADIL_PREBUILT_REPO`: `build-iso.sh` checks them against the repository's public key and refuses a build that is also given a key). The checksums are signed on the runner, by `gpg` alone.

A release has a limit of 2 GiB a file, and the image is larger, so it is cut into parts of 1900 MiB (`bombadil-VERSION-x86_64.iso.001`, `.002`) that join with `cat`. A file `SHA256SUMS` lists the parts and the whole image and `SHA256SUMS.asc` is a signature of it by the release key, so the download can be checked against the key that is in the repository:

```sh
cat bombadil-VERSION-x86_64.iso.0* > bombadil-VERSION-x86_64.iso   # the name SHA256SUMS lists
sha256sum -c SHA256SUMS                                           # the parts and the whole image all say OK; a missing file is an error
gpg --import bombadil-signing-key.asc                             # then compare its fingerprint with the repository's file
gpg --verify SHA256SUMS.asc SHA256SUMS
```

The public key to trust is the one in the repository at a commit the reader trusts (`packaging/bombadil-keyring/signing-key.asc`); the copy attached to the release is for convenience and the release notes print its fingerprint to compare. The image is a release of its own, `image-VERSION-N`, and does not move. **The publish job checks what it is about to publish and will not publish early:** it verifies `SHA256SUMS.asc` against the committed key, joins the parts and runs `sha256sum -c` strictly, and stops unless the `stable` channel holds a build, because a computer installed from the image reads that channel at its first update. The owner promotes a build first (the workflow Promote to stable, with the build the image carries or `newest`) and then publishes.

## What each kind of attacker gets

| Who | What they can do | What stops them |
|---|---|---|
| Someone who can answer at the address (a network, a DNS server) | hand pacman other files | the signature: the files are refused. They can stop an update from arriving. |
| Someone who can write to the repository's releases but has no key | upload other files, or delete the real ones | the signature again. Deleting files stops updates; it installs nothing. |
| Someone who steals the signing subkey (a leak from CI) | sign a package that every computer accepts, until the subkey is revoked | the owner replaces it with the master key (see [when the key changes](#when-the-key-changes)). Two jobs hold it (the build job of Packages and the release job of Image), and only on a run of `main`; see [who can sign](#who-can-sign) for who can read it. |
| Someone who steals the master key | extend, replace and revoke subkeys, and so make computers trust what they sign | nothing but the passphrase of the backup, and the owner's own care of the key. |
| Someone who gets the repository's write access | change the workflows so that they read the signing subkey, or change `signing-key.asc` | nothing in Bombadil beyond the key being replaceable and, once the owner sets it up, the environment `release` limited to `main` (see [who can sign](#who-can-sign)). Review of `main` before merge does not stop a run of the same repository's other branch, which happens before any review. |

### Who can sign

GitHub gives a repository's secrets to every run of the repository itself (a pull request from a branch of the same repository, a push to any branch, a run by hand) and withholds them only from a pull request of a fork. So a secret kept as a repository secret can be read by anyone who can push a branch, by writing a step that prints it in a form the log's masking does not catch, before any review. The workflows narrow this as far as a workflow can: only a run of `main` is a release, and the two jobs that import the key take the environment `release`. The rest is a setting of the repository that only the owner can make, and the secret is safe from other branches only when it is made:

1. Settings, Environments, **release**: under Deployment branches choose "Selected branches" and add `main`.
2. Move the secret `BOMBADIL_SIGNING_KEY` into that environment's secrets (Add environment secret) and then delete the repository-level one. GitHub never shows a saved secret again, so the value has to be made again, from the backup of the master key: see [Making the secret again](#making-the-secret-again).

A run of any other branch then has no secret at all, and a pull request is built with the development key whatever it changes. Until it is done the real gate is write access to the repository. Even then, anyone who can change what lands on `main` can change the workflow that holds the key, which is why `main` is the branch to protect (reviews required, no direct push).

### Making the secret again

The value of `BOMBADIL_SIGNING_KEY` is the signing subkey of the key, exported and in base64, in one line. It is made again when the secret has to move (into the environment `release`), when the subkey was extended, and when it was replaced, and it is made from the backup of the master key, `master-key-backup.asc.gpg`, with the passphrase the owner chose. `scripts/release/export-signing-secret.sh BACKUP` does it without ever printing the value: it opens the backup in a GnuPG home of its own that is gone when it ends (the passphrase is typed at the terminal and shows nothing), takes the subkey out of the master key, runs on it the check that both release workflows run on the secret (`ci-signing-key.sh`: the key is one the repository trusts, it can sign, and it does not end before the public file says), and only then puts it on the clipboard. It waits for Enter, so that the clipboard can be cleared once the value is pasted. `--github OWNER/REPO [ENVIRONMENT]` sets the secret of an environment through the GitHub CLI instead, and `--file PATH` writes a file only the owner can read. A value that fails the check is thrown away, and nothing is put anywhere.

On Windows, from PowerShell, in the Linux that holds the key:

```powershell
wsl -d bombadil
```

and in the Linux shell that opens (the distribution named in `-d` is the one the key was made in; plain `wsl` opens the default one, which may be another):

```sh
cd "$(wslpath 'C:\path\to\the\repository')"     # the repository's folder on Windows, or a clone in the Linux home
git pull
bash scripts/release/export-signing-secret.sh <where master-key-backup.asc.gpg is>
```

Type the passphrase when it asks. Then, in the browser: the repository, Settings, Environments, `release`, Add environment secret, name `BOMBADIL_SIGNING_KEY`, paste, Add secret; back in the terminal press Enter, which clears the clipboard. Then delete the repository-level secret of the same name (Settings, Secrets and variables, Actions). The next run of `main` shows "The signing key works, and is the one the repository trusts" in its job summary when the new secret is the right one. The script needs GnuPG 2.2 or newer and `base64`, and refuses to run in Git Bash.

## Forking

A fork of Bombadil that wants its own updates does what the owner did: run `scripts/release/make-signing-key.sh`, set `BOMBADIL_SIGNING_KEY` in the fork's Actions secrets, replace `packaging/bombadil-keyring/signing-key.asc` and set a new `packaging/bombadil-keyring/VERSION`, and push to `main`. No other file names an account: the workflows use the repository's own name, and the address the image carries is built from it (`BOMBADIL_RELEASES_URL`). A fork with no key still builds and tests, with the development key, and publishes nothing.

## Extending it

- **Another package in the repository**: add it to the loop in `scripts/build-package.sh`, to `publish.sh`'s file lists and to `channels.py`'s `files_of`, and to the loop in `scripts/build-iso.sh`; `verify-repo.sh` already checks every package it finds.
- **Another channel**: a release with a tag, the `Server` line `bombadil-channel` accepts (it takes any word it is shown), and a way to fill it that is not the three-day rule.
- **A different rule for stable**: it is the function `choose` in `scripts/release/channels.py`, with tests in `tests/test_channels.py`.

## Tests

| What | Where | What it proves |
|---|---|---|
| Real pacman, a real signed repository | `tests/repo/e2e.sh` (37 checks; `tests/repo/run.sh` starts it in a throwaway Arch container) | the keyring brings the key; `SigLevel = Required` is in force; an update installs; a changed package, a package or database with no signature, one signed by an unknown key, and the signature of another package are each refused with the installed package untouched; with no server the signed copy on the disk answers and an older copy does not replace a newer package; a new key arrives in a release the old key signs; a revoked key is refused; a published file is reused as it is, and a published keyring is not replaced by one of the same version that holds another key |
| The scripts | `tests/test_release.py` | the pieces of `build-package.sh`, `verify-repo.sh`, the key scripts, `ci-signing-key.sh` (a stale, ended, master-key or foreign secret is refused), `export-signing-secret.sh` (the same secret made again from the backup, a wrong passphrase or a key the repository does not trust makes nothing, and none of it is printed), `bombadil-channel`, the keyring package and scriptlet, `build-iso.sh` from signed packages with no key, and the replacement of a leaked subkey in two releases with real GnuPG, each on its own |
| The rule for stable and what a channel remembers | `tests/test_channels.py` | three days, a revert that holds a build back, one that is already inside it, the first build being the owner's call, stable never going back |
| Publishing | `tests/test_publish.py` | the order of the uploads, a published file never replaced, the older build publishing nothing, a run made again, a download that fails (retried, then an error that changes nothing), a `builds.json` that cannot be read, pruning that keeps a promotable build, promotion with the build's own database, `fetch-published.sh` |
| The files | `tests/test_packaging.py`, `tests/test_iso_profile.py` | the package's backup list, the image's package list, the signature checks in `build-iso.sh` |
| On GitHub | the Packages workflow | all of the above on a runner, and that the secret signs and the repository's key verifies it |

## Known gaps

| Gap | Effect |
|---|---|
| **A signature binds neither a channel nor a date.** pacman checks that a database is signed and not that it is newer than the one it has seen, and the same key signs `testing` and `stable`. | An attacker who can write to the releases (and has no key) can restore an older signed database, so that computers that are behind install an older build that was reverted, or copy testing's signed files into stable so that a build that never soaked is installed. Computers that are up to date only stop getting updates. Nothing installs that was not signed. A signed per-channel manifest with a build number that the update tooling checks before pacman would close it. |
| **A bad signature on Bombadil's database stops the whole `pacman -Syu`.** A database whose signature does not match (for the seconds of a publish, or when the run died between the two uploads, until it is run again), is signed by an expired or revoked subkey, or answers with an HTTP error, makes pacman stop for every repository, Arch's included. The copy on the disk is signed by the same key and fails the same way once the key has ended. | The owner's calendar is `key-status.sh` (a warning from 120 days, a stop from 30). A keyring that would fix an expired subkey cannot be installed through the failing update. |
| **The signing subkey is a secret in GitHub.** Anyone who can read the Actions secrets, or change the workflow that has them, can sign (see [who can sign](#who-can-sign)). | The master key is not there, so the subkey can be replaced, only a run of `main` imports it, and the environment `release` narrows it further once the owner sets it up. |
| **The provider command lines in the image are installed from npm at build time, unpinned.** `build-iso.sh` runs `npm install -g` of the two CLIs, as root, in the image build container. The key is not in that container, but a compromised package would be in the image the owner signs the checksums of. | The signature says the owner's build made the image, not that everything in it was reviewed. Pinning the two versions with integrity hashes is the fix. |
| **The subkey expires.** | A computer that is off for longer than the time left on the key when it last updated cannot verify the keyring that would extend it. It needs a new image or `pacman-key` by hand. |
| **The first stable build is by hand**, and the three-day rule is a count of days and reverts, not a measure of whether anyone has used the build. | A broken build that nobody ran in three days goes to stable. The VM tests of the image are what stand in front of that. A sustained rate of merges does not stall it any more (testing keeps the newest build old enough to promote), but a revert in the only old-enough build does hold it until a later build has aged. |
| **The package publish is not gated by the VM tests.** Every merge that passes the unit tests and the real-pacman test goes to `testing`; the image build is what boots it. | `testing` can hold a build that does not boot. `stable` waits three days. |
| **The installer does not check the image's signature.** | A person checks `SHA256SUMS.asc` by hand, or does not. |
| **GitHub's limits are GitHub's.** A release file is at most 2 GiB; the download address and its availability are not Bombadil's. | The image is in parts; a computer that cannot reach GitHub uses the copy on its disk. |
