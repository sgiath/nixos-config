# Astraea first install

Framework Laptop 13 Pro, Intel Core Ultra X9 388H. Build the installer from a checkout
that includes Astraea using the [USB instructions](../../README.md#install).

## Storage

Inspect the installed SSD with `lsblk -o NAME,MODEL,SIZE,TYPE,MOUNTPOINTS`. The
[layout](disko.nix) assumes the entire internal SSD is `/dev/nvme0n1`. If that is
wrong or the drive has data to keep, stop before confirming the wipe.

From the live console, `live-install astraea` shows the target and asks for
confirmation. It creates a 1 GiB EFI partition, 72 GiB of swap and a Btrfs
filesystem with the remaining space. Both swap and Btrfs are unencrypted.
Anyone with physical access to the disk can read a saved hibernation image.

Btrfs keeps `/`, `/home`, `/nix`, `/var/lib/docker` and `/var/log` in separate
subvolumes. Snapper takes hourly snapshots of root and home while the machine
is running. Each has its own snapshot subvolume mounted at `.snapshots` and
keeps 24 hourly, 7 daily and 4 weekly snapshots after cleanup. They share the
same disk and free space. A root snapshot excludes home, Nix, Docker and logs.

Check snapshots with `sudo snapper -c root list` and `sudo snapper -c home list`.
Check free space with `sudo btrfs filesystem usage /`. One monthly scrub covers
all subvolumes. Check its last run with `sudo btrfs scrub status /`.

## Enrollment

1. Before rebooting, add the printed SSH-to-age recipient to [the SOPS configuration](../../.sops.yaml)
   and the shared creation rule alongside Pallas. From the live checkout, run
   `sops updatekeys -y secrets/secrets.yaml` and `sops updatekeys -y secrets/nebula.yaml`.
   The latter already contains Astraea's signed certificate and key.
2. Rerun `sudo nixos-install --flake "$HOME/nixos#astraea" --no-root-passwd` and
   copy the updated checkout as described in the [install instructions](../../README.md#install).
   Repeating the wipe destroys the new installation.
3. After boot, verify the hybrid SSH host key locally. Save the type and key fields
   of `/etc/ssh/ssh_host_mldsa44_ed25519_key.pub` in `secrets/astraea-ssh-host.pub`
   and add `astraea` to `pqHosts` in [security.nix](../../modules/nixos/common/security.nix).
   Deploy the peer and SSH changes to the other hosts before remote updates.
4. Check `nebula@sgiath.service` and the user service `t3code.service`. Use
   `t3 pair` to pair T3 Code over Nebula at `http://astraea.nebula.internal:3773`.
   Enroll in CrazyEgg WARP with `warp-cli registration new crazyegg` and verify
   the device serial against the posture policy.

## Sleep and resume

Closing the lid suspends the undocked laptop. After two hours on battery or
sooner at low battery, systemd wakes it to hibernate to `astraea-swap`. The
timer waits while plugged in. Closing the lid while docked has no effect.

On first boot, check `swapon --show` for zram and the disk partition. Save
open work, then test `systemctl hibernate` and verify the same session resumes
before relying on lid-close hibernation. Boot the same generation to resume.
Never mount or modify the filesystem from another OS while hibernated.

## Hardware checks

Check the internal display with `hyprctl monitors` (expected `eDP-1` at 2×),
touch input, audio, Wi-Fi, fingerprint enrollment, suspend and resume on battery,
and USB-C display hotplug. Check for firmware updates with `fwupdmgr get-updates`.
With the external display focused, touch the internal panel and verify the input
lands on that panel.

Enroll a finger with `fprintd-enroll`. Test fingerprint login at the greeter,
then let the five-second prompt expire and log in with a password. If you use
Noctalia, test both unlock methods there too. Its password prompt should
work immediately, even with a fingerprint enrolled.

For the WisdPi card, check the negotiated link rate on a 10 GbE switch and
measure throughput separately. If the link negotiates below 10 Gb/s, check
`journalctl -k -b -g 'r8152|rtl8159'`. Linux 7.4 requests `rtl_nic/rtl8159-1.fw`,
which is absent from linux-firmware 20261124. The driver can use the card's
onboard firmware, so a missing file alone does not establish the cause.
