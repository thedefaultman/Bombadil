# Releases: the signed repository and the install image

> **Status:** Built, and run on GitHub's runners up to the first publish, which happens when it merges. On `main`: the signed repository (every package and both databases carry a detached signature, and a computer requires them), the package `bombadil-keyring` that carries the key, the release key's two parts (a master key that stays with the owner and a signing subkey that CI holds), the two channels `testing` and `stable` as GitHub releases, the workflow that builds, signs and publishes each merge to `testing`, the rule and the workflow that move a build to `stable`, the `bombadil-channel` command, and the workflow that builds the install image and tests it in virtual machines. Not built: updates as a turn in the pill that shows these channels (piece 7), a signature check of the image by the installer itself, and protection against a repository that serves an older signed build (see [known gaps](#known-gaps)).  
> **Code:** `scripts/build-package.sh`, `scripts/build-iso.sh`, `scripts/build-in-container.sh`, `scripts/release/` (`make-signing-key.sh`, `dev-key.sh`, `verify-repo.sh`, `key-status.sh`, `publish.sh`, `channels.py`), `packaging/bombadil-keyring/` (`PKGBUILD`, `bombadil-keyring.install`, `signing-key.asc`, `VERSION`, `revoked`), `packaging/bombadil/root/etc/pacman.d/bombadil.conf`, `packaging/bombadil/root/etc/pacman.d/bombadil-channel`, `packaging/bombadil/root/usr/bin/bombadil-channel`, `.github/workflows/packages.yml`, `.github/workflows/promote.yml`, `.github/workflows/image.yml`, `tests/repo/e2e.sh`, `tests/repo/run.sh`, `tests/test_channels.py`, `tests/test_publish.py`, `tests/test_release.py`  
> **Design:** [Bombadil, installed, piece 6](../design/installed-os-brief.md#after-these-in-order); decisions [D-1137](../decisions/installed-os-and-updates.md#d-1137), [D-1163](../decisions/installed-os-and-updates.md#d-1163), [D-1199](../decisions/installed-os-and-updates.md#d-1199), [D-1202](../decisions/installed-os-and-updates.md#d-1202) and [D-1219](../decisions/installed-os-and-updates.md#d-1219)  
> **Verified:** against the branch that made it. Real pacman 7 in an Arch container ran `tests/repo/e2e.sh` (36 checks: a signed update installs, seven kinds of changed or foreign update are refused with the installed package untouched, a computer with no server falls back to the signed copy on the disk, a new key arrives in a release the old key signed, and a revoked key is refused). The Packages workflow ran on GitHub's runners: the tests, a build signed with the owner's real signing subkey, and the check that the repository's public key verifies what the secret signs. The pretend GitHub in `tests/test_publish.py` follows the rules of `gh` that matter here; what only the real GitHub shows (asset names, limits) was read from its documentation and is checked by the first publish. Not run for this page: a real `pacman -Syu` on an installed machine from a published channel, and the Mermaid diagrams.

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

`bombadil-keyring` installs three files in `/usr/share/pacman/keyrings`, which is where `pacman-key --populate` looks: `bombadil.gpg` (the public key), `bombadil-trusted` (one line, `FINGERPRINT:4:`, which is "fully trusted"), and `bombadil-revoked` (the fingerprints that must be refused). The package's scriptlet runs `pacman-key --populate bombadil` after an install or an upgrade, when pacman's keyring exists, and never fails the transaction. The stick's `pacman-init.service` and the installer's chroot both run a bare `pacman-key --populate`, which loads every keyring in that folder, so a machine has the key before its first `pacman -Syu`.

`bombadil-revoked` is read by `pacman-key` line by line and with no comment skipping, so the build writes only 40-digit fingerprints into it; the comments live in `packaging/bombadil-keyring/revoked`.

A keyring's version is the day (`YYYYMMDD`) and follows what it holds: a computer takes a keyring only when its version is higher. `packaging/bombadil-keyring/VERSION` holds the version and the `sha256` of `signing-key.asc` followed by `revoked`. A release build stops if the key file or the list changed and `VERSION` did not, so a changed key cannot ship under an old version number.

### When the key changes

Four things can happen, and each has a path that works with how pacman verifies:

- **The subkey nears its end.** A subkey that has expired makes every signature it ever made fail, the old ones too, and a new keyring that would fix it cannot be installed because it is signed by the same expired subkey. So the end has to be dealt with before it comes. `key-status.sh` reads the public key: more than 120 days left is quiet, fewer is a warning in every Packages run, fewer than 30 stops a release. The owner extends the subkey with the master key (`gpg --import` of the backup, `gpg --edit-key FINGERPRINT`, `key 1`, `expire`), exports the public key, replaces `signing-key.asc`, sets a new `VERSION`, and merges. The next release carries the longer-lived key, and every computer that updates before the old end has it. A computer that was off for the whole remaining time needs the new keyring by hand or a new image.
- **The subkey leaks.** The owner revokes it with the master key, adds a new subkey, and exports the public key, which now carries the revocation and the new subkey. Computers still hold the old public key and believe the old subkey, so the new keyring can reach them only in a release the old subkey signs. The first release after the change is therefore signed by the old subkey (the owner has its secret in the master key's backup) and carries the new public key; a computer that installs it refuses the old subkey from then on, and the releases after it are signed by the new one. Until a computer has updated, whoever holds the leaked subkey can sign a package it accepts, so the replacement is done at once.
- **A key must stop being trusted altogether** (a master key that leaked, or one replaced on purpose): its fingerprint goes into `revoked` and the keyring's `VERSION` moves. `bombadil-revoked` makes pacman refuse the key even though an older keyring trusted it. A key in the revoked list is refused even though an older keyring trusted it (tested: a release signed by it is refused after the keyring that revokes it is installed).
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
- **`file:///var/lib/bombadil/repo`** is a signed copy of the repository the image was built from, on every image. It needs no network. Pacman tries servers in order, so the internet is read first and the copy is used when it does not answer; a failed first server prints one error line and the update goes on (tested). The copy is older than anything on the internet, and pacman does not downgrade an installed package, so it never replaces a newer one.
- **A test build** (`BOMBADIL_DEV_SERVER`) also lists the VM's host (`http://10.0.2.2:8123`) first. A release never does.

**`bombadil-channel`** reads or changes which channel the computer follows: `bombadil-channel` prints `stable`, `testing`, or `custom` (an address that is not one of the two); `sudo bombadil-channel testing` rewrites the last word of the first `Server` line and removes the downloaded database, because pacman asks for a database only when it is newer than the one it has, and a database from another channel is not. It refuses a line that is not a Bombadil channel, and a file that is not there.

## The channels

| Channel | Gets | Who follows it | The release |
|---|---|---|---|
| `testing` | every merge to `main` that passes the tests | the owner, and anyone who runs `bombadil-channel testing` | tag `testing` |
| `stable` | the newest testing build that has been there for **three days** with nothing reverted since ([D-1219](../decisions/installed-os-and-updates.md#d-1219)), or a build the owner names | every computer by default | tag `stable` |

Both are releases of the repository itself, and neither is marked "latest", so the repository's Releases page still shows the install image as the latest (`testing` is also marked a pre-release). A computer reads `https://github.com/OWNER/REPO/releases/download/TAG/` (the repository's own name; nothing in the repository names an account).

### What a channel holds

Next to the packages of the builds it keeps (the newest five), a channel holds:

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

`.github/workflows/packages.yml` runs on every pull request, every push to `main`, and by hand. The tests job runs the packaging and release tests as root (one test reads a file `systemd-sysusers` makes unreadable to anyone else), `tests/repo/run.sh` (real pacman, a throwaway Arch container) and `check_docs.py`. The whole test suite runs beside it and does not stop a build yet. The build job holds the key and cannot write to releases; the publish job can write to releases and holds no key, so a mistake or a compromise in one does not give the other's power. A pull request, and a run with no key, build with the development key and publish nothing, and say so in a notice.

`publish.sh` puts files in this order, which is what keeps computers working while it runs: the packages and the per-build databases first (a name that is already there has to be the same bytes, or the publish stops); then `bombadil.db` and `bombadil.files` with their signatures, which is the moment the channel moves; then `builds.json`; last, the files no kept build uses any more are deleted. A computer that reads between the database and its signature sees a signature that does not match, refuses it, and tries again at its next update, having installed nothing. A build older than the channel's newest, which can happen when two merges build at once, publishes nothing, and publishes run one at a time (the `publish-packages` concurrency group).

### Moving a build to stable

`.github/workflows/promote.yml` runs every day at 06:17 UTC and by hand. It reads both channels' `builds.json`, and `channels.py choose` picks the newest testing build that is newer than the one in stable, has been in testing for three days, and carries no commit that a later commit on `main` reverted (a commit whose message says `This reverts commit …` for a commit the build carries on top of what stable has). The build goes on only when one is picked. `publish.sh promote` then copies that build's own files from testing (it does not rebuild or re-sign anything: stable holds the very bytes testing held), checks every signature with the repository's key, and moves the channel.

**The first build in stable, and any build the rule would not pick, are the owner's call.** The schedule never makes the first one. The owner runs the workflow by hand and either names a build (`2026.12.25-131`) or says `newest`; it goes, and it still cannot go backwards.

## The install image

`.github/workflows/image.yml` builds the image twice and publishes the second:

- **The test image**, built with `BOMBADIL_TEST_ENTRIES=1` and the development key: the boot entries the virtual machines use, and a key that exists only in that run. It is booted under KVM in the modes of `scripts/test-vm.sh` (`live`, `install` and `update`), which is how a change to the installer, the smoke test or the package is shown to work in a real boot. It is never published.
- **The release image**, built as a release: the release key, the address of the repository's releases, and the packages of the commit taken from `testing` as they are published, so the package on the image is the very file computers get. The workflow says so when `testing` holds no build of the commit.

A release has a limit of 2 GiB a file, and the image is larger, so it is cut into parts of 1900 MiB (`bombadil-VERSION-x86_64.iso.001`, `.002`) that join with `cat`. A file `SHA256SUMS` lists the parts and the whole image and `SHA256SUMS.asc` is a signature of it by the release key, so the download can be checked against the key that is in the repository:

```sh
cat bombadil-*.iso.0* > bombadil.iso
sha256sum --ignore-missing -c SHA256SUMS
gpg --verify SHA256SUMS.asc SHA256SUMS      # with signing-key.asc imported
```

The image is a release of its own, `image-VERSION-N`, and does not move. Before it is announced the build in it goes to stable, so the first `pacman -Syu` of a computer installed from it finds the channel its image names.

## What each kind of attacker gets

| Who | What they can do | What stops them |
|---|---|---|
| Someone who can answer at the address (a network, a DNS server) | hand pacman other files | the signature: the files are refused. They can stop an update from arriving. |
| Someone who can write to the repository's releases but has no key | upload other files, or delete the real ones | the signature again. Deleting files stops updates; it installs nothing. |
| Someone who steals the signing subkey (a leak from CI) | sign a package that every computer accepts, until the subkey is revoked | the owner revokes it with the master key (see [when the key changes](#when-the-key-changes)). The build job is the only holder, and a pull request never reaches it. |
| Someone who steals the master key | extend, replace and revoke subkeys, and so make computers trust what they sign | nothing but the passphrase of the backup, and the owner's own care of the key. |
| Someone who gets the repository's write access | change the workflows so that they read the signing subkey, or change `signing-key.asc` | nothing in Bombadil beyond the key being revocable: guard `main` with review before merge. A GitHub environment that holds the secret and needs a person's approval would make every signing wait for one (not set up). |

## Forking

A fork of Bombadil that wants its own updates does what the owner did: run `scripts/release/make-signing-key.sh`, set `BOMBADIL_SIGNING_KEY` in the fork's Actions secrets, replace `packaging/bombadil-keyring/signing-key.asc` and set a new `packaging/bombadil-keyring/VERSION`, and push to `main`. No other file names an account: the workflows use the repository's own name, and the address the image carries is built from it (`BOMBADIL_RELEASES_URL`). A fork with no key still builds and tests, with the development key, and publishes nothing.

## Extending it

- **Another package in the repository**: add it to the loop in `scripts/build-package.sh`, to `publish.sh`'s file lists and to `channels.py`'s `files_of`, and to the loop in `scripts/build-iso.sh`; `verify-repo.sh` already checks every package it finds.
- **Another channel**: a release with a tag, the `Server` line `bombadil-channel` accepts (it takes any word it is shown), and a way to fill it that is not the three-day rule.
- **A different rule for stable**: it is the function `choose` in `scripts/release/channels.py`, with tests in `tests/test_channels.py`.

## Tests

| What | Where | What it proves |
|---|---|---|
| Real pacman, a real signed repository | `tests/repo/e2e.sh` (`tests/repo/run.sh` starts it in a throwaway Arch container) | the keyring brings the key; `SigLevel = Required` is in force; an update installs; a changed package, a package or database with no signature, one signed by an unknown key, and the signature of another package are each refused with the installed package untouched; with no server the signed copy on the disk answers and an older copy does not replace a newer package; a new key arrives in a release the old key signs; a revoked key is refused; a published file is reused as it is |
| The scripts | `tests/test_release.py` | the pieces of `build-package.sh`, `verify-repo.sh`, the key scripts, `bombadil-channel` and the keyring scriptlet, each on its own |
| The rule for stable and what a channel remembers | `tests/test_channels.py` | three days, a revert that holds a build back, one that is already inside it, the first build being the owner's call, stable never going back |
| Publishing | `tests/test_publish.py` | the order of the uploads, a published file never replaced, the older build publishing nothing, pruning, promotion with the build's own database |
| The files | `tests/test_packaging.py`, `tests/test_iso_profile.py` | the package's backup list, the image's package list, the signature checks in `build-iso.sh` |
| On GitHub | the Packages workflow | all of the above on a runner, and that the secret signs and the repository's key verifies it |

## Known gaps

| Gap | Effect |
|---|---|
| **A repository can serve an older signed build.** pacman checks that a database is signed and not that it is newer than the one it has seen, and does not downgrade, so the effect is a computer that stops getting updates. | An attacker who can write to the releases could hold every computer back by restoring an older, signed database. Nothing installs that was not signed. |
| **The signing subkey is a secret in GitHub.** Anyone who can read the Actions secrets, or change the workflow that has them, can sign. | The master key is not there, so the subkey can be revoked, and only the build job has it. |
| **The subkey expires.** | A computer that is off for longer than the time left on the key when it last updated cannot verify the keyring that would extend it. It needs a new image or `pacman-key` by hand. |
| **The first stable build is by hand**, and the three-day rule is a count of days and reverts, not a measure of whether anyone has used the build. | A broken build that nobody ran in three days goes to stable. The VM tests of the image are what stand in front of that. |
| **The package publish is not gated by the VM tests.** Every merge that passes the unit tests and the real-pacman test goes to `testing`; the image build is what boots it. | `testing` can hold a build that does not boot. `stable` waits three days. |
| **The installer does not check the image's signature.** | A person checks `SHA256SUMS.asc` by hand, or does not. |
| **GitHub's limits are GitHub's.** A release file is at most 2 GiB; the download address and its availability are not Bombadil's. | The image is in parts; a computer that cannot reach GitHub uses the copy on its disk. |
