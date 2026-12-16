# Linux: The Complete Learning Roadmap

*From your first command to kernel internals. Every part is checked against the exam blueprints and release data that were current on 2026-12-15.*

---

## How to Use This Roadmap

Picture a server that stops answering at 2 a.m. You log in over the network, type a command, and the screen says the disk is full, yet nothing you list looks large. Fixing that takes five separate skills at once: moving around the filesystem, reading permissions, knowing what a process is, finding which mount holds the data, and reading logs. This roadmap is ordered so that each of those skills exists before the next chapter needs it.

Chapters run from basic to advanced, and a chapter only leans on earlier ones. Each chapter write-up has the same four parts:

- **What you get:** one or two sentences on what you will be able to do afterward.
- **Numbered sections:** the actual contents, written the way a textbook table of contents lists subsections.
- **Lab:** one hands-on task that proves you understood.
- **Maps to:** the official exam objectives the chapter covers, so nothing in a blueprint is orphaned.

Nothing is dropped for being "too easy" or "too advanced." If a topic appears in a current blueprint, in your Backend Engineering outline (Chapter 2, Operating System and Linux Essentials), or in a standard Linux curriculum, it has a home here.

---

## The Landscape in December 2026 (Verified Snapshot)

Linux changes fast enough that an old roadmap teaches dead habits. These are the facts this outline was built against.

- **Kernel.** Linux 7.3 was released on 2026-10-18. Point release 7.3.8 shipped on 2026-12-06, and 7.4 was expected later in December. Long-term branches still supported: 6.18, 6.12, 6.6 and 6.1. The 5.10 and 5.15 branches reach end of life this month. Kernel.org lists 6.18 and 6.12 as maintained until December 2028, and 6.6 and 6.1 until December 2027.
- **Distributions.** Ubuntu 26.04 LTS shipped 2026-04-23. Debian 13 "Trixie" shipped 2025-08-09. Red Hat Enterprise Linux (RHEL) 10 shipped 2025-05-20, and release 10.3 arrived in November 2026. Fedora 45 arrived in November 2026.
- **systemd.** Version 262 (tagged 2026-09-22) is the latest stable release, and 263-rc1 (2026-11-27) adds the first Rust code. Version 260 (March 2026) stopped supporting old-style SysV init scripts. The project now aims for a release every quarter.
- **Linux From Scratch (LFS).** Version 13.1 is dated 2026-08-31. Since 13.0, the book supports only systemd, and the SysV edition stays frozen at 12.4.

**Four changes that reshape what you study:**

1. The LPIC-1 exam objectives still ask about SysVinit and Upstart, while upstream systemd no longer runs SysV scripts. This roadmap teaches systemd first and treats SysV as something you recognize on older machines.
2. Red Hat's current RHCSA objective list adds Flatpak and systemd timer units, and contains no container objectives. Containers still matter for LFCS and Linux+, so they get their own part.
3. LPI's own "future changes" notes plan to remove `ifup`/`ifdown` and the legacy `net-tools` commands from LPIC-1. You learn the modern `ip` toolset first and the old commands second, so you can read old documentation.
4. The Linux Foundation's LFCS weights differ between older articles and the official page. The official page (modified 2026-11-25) is the reference: Operations Deployment 25%, Networking 25%, Storage 20%, Essential Commands 20%, Users and Groups 10%.

---

## Certification Blueprints Used as the Spine

A blueprint is the official list of skills an exam measures. Using several vendors' lists, instead of one, keeps the roadmap from absorbing any single company's blind spots.

| Name | What it is | Current version checked |
|---|---|---|
| Linux Essentials (LE) | Entry certificate from the Linux Professional Institute (LPI), 40 questions in 60 minutes | Version 2.0, exam 010-200 (the older 010-160 stays available until April 2027) |
| LPIC-1 | LPI's first professional level, two exams (101 and 102) | Version 5.0, exams 101-500 and 102-500 |
| LPIC-2 | LPI's second level, two exams (201 and 202) | Version 4.5, exams 201-450 and 202-450 |
| LFCS | Linux Foundation Certified System Administrator, a two-hour hands-on exam done in a command line | Five domains, listed on the Linux Foundation site |
| RHCSA | Red Hat Certified System Administrator, hands-on, exam EX200 | Based on RHEL 10 |
| Linux+ | CompTIA's Linux certification, up to 90 questions in 90 minutes | Version 8, exam XK0-006 (launched 2025-07-15) |

Linux+ domains: System Management 23%, Services and User Management 20%, Security 18%, Automation, Orchestration and Scripting 17%, Troubleshooting 22%.

---

## Vocabulary You'll Meet in the Chapter Titles

Short definitions, ordered so that each term only leans on the ones above it. Chapter write-ups define anything more specific at the moment it appears.

- **Kernel:** the core program that owns the hardware and hands out CPU time, memory, disk and network access to everything else.
- **Userspace:** everything that runs on top of the kernel: your shell, editors, servers and scripts.
- **Distribution (distro):** a complete operating system built around the kernel, with tools, a package system and an installer. Ubuntu, Debian and RHEL are distributions.
- **Shell:** the program that reads the commands you type and runs them. Bash is the most common one.
- **Command line:** the text interface where you talk to the shell.
- **Process:** a running program, with its own memory and an ID number.
- **Daemon (service):** a process that runs in the background, waiting to do work, such as a web server.
- **Package and repository:** a package is a program bundled for installation; a repository is a server holding many packages.
- **Filesystem:** the way a disk's bytes are organized into files and folders.
- **Filesystem Hierarchy Standard (FHS):** the agreed map of which top-level folder holds what.
- **Permissions and Access Control List (ACL):** permissions say who may read, write or run a file; an ACL adds finer, per-person rules on top.
- **Firmware (BIOS, UEFI):** the first software that runs when a machine powers on. UEFI is the modern replacement for the older BIOS.
- **Bootloader:** the small program that firmware starts, whose job is to load the kernel.
- **initramfs:** a tiny temporary filesystem loaded into memory during boot to help the kernel reach the real disk.
- **Init system and systemd:** the first process the kernel starts, which then starts everything else. systemd is today's dominant one.
- **Unit:** systemd's name for a thing it manages: a service, a mount, a timer, and so on.
- **Kernel module:** a piece of kernel code, such as a driver, loaded on demand.
- **Partition:** a slice of a disk treated as its own device.
- **Logical Volume Manager (LVM):** a layer that pools disks so storage can be resized without repartitioning.
- **RAID (Redundant Array of Independent Disks):** combining several disks for speed, safety, or both.
- **Swap:** disk space used as overflow when memory fills.
- **Mount:** attaching a filesystem to a folder so it becomes reachable.
- **Network File System (NFS) and SMB/Samba:** two ways to share folders over a network. SMB is the Windows-style protocol; Samba is the Linux implementation of it.
- **TCP/IP, IPv4, IPv6:** the rulebook of internet communication; IPv4 and IPv6 are its two address formats.
- **Domain Name System (DNS):** the internet's phone book, turning names into addresses.
- **Dynamic Host Configuration Protocol (DHCP):** how a machine automatically receives its network settings.
- **Network Time Protocol (NTP):** how machines keep their clocks agreeing.
- **Firewall and Network Address Translation (NAT):** a firewall filters packets by rule; NAT rewrites addresses so many machines can share one.
- **Secure Shell (SSH):** encrypted remote login and file copy.
- **Transport Layer Security (TLS):** the encryption behind HTTPS.
- **Lightweight Directory Access Protocol (LDAP):** a protocol for looking up users and other records in a central directory.
- **Pluggable Authentication Modules (PAM):** Linux's swappable login-checking machinery.
- **Security-Enhanced Linux (SELinux):** a kernel feature that confines programs with a second, stricter set of rules (mandatory access control, MAC).
- **Namespaces and control groups (cgroups):** kernel features that give a process its own private view of the system (namespaces) and cap how much it can use (cgroups).
- **Container:** a process wrapped in namespaces and cgroups so it behaves like a tiny separate machine.
- **Virtual machine (VM) and hypervisor:** a VM is a whole simulated computer; the hypervisor is the software that runs it.
- **cron and timer:** tools that run commands on a schedule.
- **Journal and syslog:** two systems that collect log messages.
- **Regular expression (regex):** a compact pattern language for matching text.
- **Git:** a tool that records every version of a set of files.
- **Ansible and Puppet:** tools that configure many machines from written descriptions.
- **Long-Term Support (LTS):** a release kept patched for years.
- **eBPF:** a way to run small, verified programs inside the kernel for tracing and networking.
- **System call:** the doorway a program uses to ask the kernel for something.

---

## Roadmap at a Glance

```text
 [0 Orient] -> [1 Shell] -> [2 Users, Processes]
                                   |
        +--------------------------+
        v
 [3 Boot, Kernel] -> [4 Storage] -> [5 Software]
                                         |
        +--------------------------------+
        v
 [6 Networking] -> [7 Services] -> [8 Desktop]
                                         |
        +--------------------------------+
        v
 [9 Security] -> [10 VMs, Containers] -> [11 Automation]
                                              |
        +-------------------------------------+
        v
 [12 Perf, Debug] -> [13 Under the Hood] -> [14 Capstone]
```

---

## Table of Contents

### PART 0: Orientation
1. What Linux Is, and What It Is Not
2. Distributions, Release Models, and Support Lifecycles
3. Building Your Lab: Physical, Virtual, WSL, and Cloud Installs

### PART 1: The Command Line
4. First Steps at the Shell
5. Getting Help: Man Pages, Info, and Built-in Documentation
6. Files, Directories, and Paths
7. The Filesystem Hierarchy Standard (FHS)
8. Archives and Compression
9. Streams, Pipes, and Redirection
10. Processing Text with Filters
11. Regular Expressions, grep, sed, and awk
12. Editing Text: vi/vim, nano, and Friends
13. Permissions, Ownership, Links, and ACLs
14. The Shell Environment and Its Startup Files
15. Shell Scripting

### PART 2: Users, Privileges, and Processes
16. Users and Groups
17. Elevating Privileges: su and sudo
18. Processes and Job Control
19. Priorities, Scheduling Policy, and Resource Limits

### PART 3: Hardware, Boot, and the Kernel
20. Hardware and Device Access
21. Firmware, Bootloaders, and the Boot Sequence
22. Init Systems and systemd Fundamentals
23. The Kernel: Components, Modules, and Parameters
24. Compiling and Managing Kernels
25. System Recovery and Rescue

### PART 4: Storage and Filesystems
26. Disk Layout and Partitioning
27. Filesystems: ext4, XFS, Btrfs, VFAT, exFAT, and Others
28. Mounting: mount, fstab, Mount Units, and Automounters
29. Maintaining Filesystems and Troubleshooting Disk Space
30. Swap and Memory Management
31. Logical Volume Manager (LVM)
32. Software RAID and Advanced Storage Devices
33. Remote Filesystems and Network Block Devices
34. Backup and Restore

### PART 5: Software Management
35. Shared Libraries and Dynamic Linking
36. Debian Package Management
37. RPM, DNF, Zypper, Flatpak, and apk
38. Building Software from Source

### PART 6: Networking
39. Networking Fundamentals: TCP/IP
40. Configuring Network Interfaces
41. Name Resolution and the DNS Client
42. Routing, Bridges, and Bonding
43. Network Troubleshooting and Monitoring
44. Time Synchronization
45. Packet Filtering, Firewalls, and NAT
46. OpenSSH and Secure Remote Access
47. Network Servers I: DNS with BIND
48. Network Servers II: DHCP and IPv6 Router Advertisements
49. Web Servers, Reverse Proxies, Load Balancers, and TLS Certificates
50. File-Sharing Servers: Samba, NFS, and FTP
51. Mail Services
52. Directory Services: LDAP, SSSD, and Kerberos
53. Virtual Private Networks

### PART 7: Operating a Running System
54. Services with systemd in Depth
55. Scheduling: cron, at, and systemd Timers
56. Logging: rsyslog, the Journal, logrotate, and Login Messages
57. Localization and Internationalization
58. Printing with CUPS

### PART 8: Graphical Linux
59. X11, Wayland, Desktop Environments, Remote Desktops, and Accessibility

### PART 9: Security
60. Security Foundations and Host Hardening
61. Pluggable Authentication Modules (PAM) and Account Security
62. Cryptography in Practice: GnuPG, OpenSSL, and Disk Encryption
63. SELinux and Other Linux Security Modules
64. Auditing, Scanning, Intrusion Detection, and Compliance

### PART 10: Virtualization, Containers, and Cloud
65. Virtual Machines with libvirt and KVM
66. Containers: Namespaces, cgroups, and Container Engines
67. Linux in the Cloud

### PART 11: Automation and Tooling
68. Git for Administrators
69. Python for Linux Administrators
70. Configuration Management, Orchestration, and CI/CD
71. Using AI Assistance Responsibly

### PART 12: Performance, Capacity, and Troubleshooting
72. Measuring Resource Usage
73. Capacity Planning and Monitoring
74. Performance Tuning
75. Tracing and Profiling: strace, perf, and eBPF
76. A Systematic Troubleshooting Playbook

### PART 13: Under the Hood
77. The Programming Interface: System Calls, Processes, Signals, and File Descriptors
78. Sockets, I/O Models, and Memory Internals
79. A Tour of Kernel Architecture
80. Kernel Development, Rust in the Kernel, and Contributing
81. Linux From Scratch

### PART 14: Capstone and Certification Map
82. Capstone Projects
83. Certification Crosswalk and Coverage Checks

---

## Chapter Details

*The sections below are added part by part.*

---

## PART 0: Orientation

### Chapter 1: What Linux Is, and What It Is Not

**What you get:** a clear picture of which piece of "Linux" is the kernel, which is a distribution, and which is merely software that happens to run on top, so that later chapters never blur them.

```text
+-------------------------------------------+
|  Your programs, scripts, containers       |
+-------------------------------------------+
|  Shell, system tools, libraries           |
+-------------------------------------------+
|  System calls (the doorway to the kernel) |
+-------------------------------------------+
|  Kernel: scheduler, memory, files, network|
+-------------------------------------------+
|  Hardware: CPU, RAM, disks, network cards |
+-------------------------------------------+
```

- 1.1 Kernel, userspace, and distribution: who owns what, and why "Linux" usually means all three at once.
- 1.2 Unix lineage, the GNU project, and POSIX (a published standard describing how Unix-like systems should behave): where the commands you will type came from.
- 1.3 Free software and open source: the philosophy, copyleft (licenses that require changes to stay open) versus permissive licenses, the GPL and BSD licenses, Creative Commons for open content, the Free Software Foundation and the Open Source Initiative, proprietary versus free software, and the ideas of digital autonomy and digital sovereignty.
- 1.4 Where Linux runs: desktops, laptops, servers, virtual machines, cloud instances, embedded systems, high-performance computing clusters, and how Android relates to Linux. Client and server roles.
- 1.5 A tour of major open source applications by purpose: office and desktop programs, web and collaboration applications, server software, programming languages, and the package tools that install them.
- 1.6 The community and careers: how kernel and distribution communities work, where certifications fit, and what a path from beginner to engineer looks like.
- 1.7 Safe habits from day one: strong passwords, password managers, multi-factor authentication, passkeys, why HTTPS and encrypted storage matter, and careful handling of USB devices.
- 1.8 Awareness only, for now: virtualization, containers and cloud computing; common text editors; configuration management tools. Each returns later with full chapters.

**Lab:** On any Linux machine, find the kernel version and the distribution name, then label each of the five layers above with one real program you can see on the system.

**Maps to:** LE 011.1, 011.2, 011.3, 011.4.

---

### Chapter 2: Distributions, Release Models, and Support Lifecycles

**What you get:** the ability to read a distribution's calendar and choose one on purpose, instead of by whatever the tutorial happened to use.

- 2.1 The major families and their members:
  - Debian-based: Debian GNU/Linux, Ubuntu, Raspberry Pi OS.
  - Enterprise Linux-based: Red Hat Enterprise Linux, AlmaLinux, Rocky Linux, Fedora Linux, CentOS Stream.
  - SUSE-based: SUSE Linux Enterprise, openSUSE Leap, openSUSE Tumbleweed.
  - Alpine Linux, in its main and edge streams.
- 2.2 How the Red Hat family flows: Fedora as the fast-moving upstream, CentOS Stream in the middle, RHEL as the commercial release, and the rebuilds (AlmaLinux, Rocky Linux) that follow RHEL.
- 2.3 Release models: Long-Term Support (LTS), stable, testing and unstable, rolling releases, and alpha and beta versions.
- 2.4 Reading a lifecycle table. Worked examples from today's calendar: Ubuntu 26.04 LTS, 24.04 LTS and 22.04 LTS with their end dates; Debian 13's full-support and long-term-support windows; RHEL 10 minor releases; Fedora's short cycle.
- 2.5 Kernel branches versus distribution kernels: mainline, stable and long-term kernels on kernel.org, how a distribution freezes and patches its own, and hardware enablement updates that deliver newer kernels to older LTS releases.
- 2.6 Choosing a distribution for a purpose: learning enterprise skills, running servers, tiny container images, desktops, and building your own.
- 2.7 Distribution-neutral versus distribution-specific skills: why the LFCS exam is independent of any one distribution, where LPIC covers both Debian and RPM tools, and where RHCSA is deliberately Red Hat only.

**Lab:** Boot two different families in virtual machines, compare `/etc/os-release`, and fill in a table of each one's release model and end-of-support date.

**Maps to:** LE 011.1, 011.2.

---

### Chapter 3: Building Your Lab: Physical, Virtual, WSL, and Cloud Installs

**What you get:** a safe machine you can break on purpose, plus the habit of snapshotting before every experiment.

- 3.1 What a Linux lab needs: CPU and memory budgets, disk space, and a hypervisor (software that runs virtual machines).
- 3.2 Installation media: ISO files, operating system images, and verifying a download with a checksum.
- 3.3 Installing on a physical computer, in a virtual machine, and alongside another operating system in a dual-boot setup. Installer decisions you will meet again in Part 4: partitions, user creation, network, and software selection. The Red Hat installer (Anaconda) and Debian-style installers.
- 3.4 Windows Subsystem for Linux (WSL): what it is, and where it stops being a real Linux machine.
- 3.5 Linux in cloud instances: provisioning from an image and first login over SSH.
- 3.6 A Raspberry Pi as a low-cost second lab.
- 3.7 Differences between Windows, macOS and Linux that trip up newcomers: case sensitivity, path separators, line endings, and permissions.
- 3.8 Lab discipline: a clean base snapshot, a notes file, and the "break it, then repair it" rhythm used for every later chapter.

**Lab:** Install a minimal server, take a snapshot named `base`, then delete `/etc` entries on purpose and restore from the snapshot.

**Maps to:** LE 014.1; supports every hands-on exam (LFCS, RHCSA).

---

## PART 1: The Command Line

### Chapter 4: First Steps at the Shell

**What you get:** fluency in how a command is built, found and run, which is the grammar every later chapter speaks.

- 4.1 Terminals, consoles, shells and prompts: which is which. Bash as the default shell, and awareness that others exist.
- 4.2 Anatomy of a command: the command name, options (short and long) and arguments.
- 4.3 Built-in commands versus executable files, and how `type`, `which` and `command -v` tell them apart. The `PATH` variable and the directories on it: `/bin`, `/usr/bin`, `/usr/sbin`, `/sbin`. Running a command inside and outside the path.
- 4.4 Variables: shell variables versus environment variables, with `echo`, `env`, `export`, `set` and `unset`.
- 4.5 Quoting: single quotes, double quotes and backslashes, and what the shell does to your text before a command ever sees it.
- 4.6 History and editing: `history`, `.bash_history`, reverse search, tab completion and line-editing keys.
- 4.7 Chaining commands on one line with `;`, `&&` and `||`; exit status as the result every command returns; `pwd` and `uname`.
- 4.8 Getting a shell prompt: virtual consoles, graphical terminals and remote logins; root versus standard users; switching users in a multi-user session (the full story of boot targets arrives in Chapter 22).

**Lab:** Write one line that prints the kernel name only if the current directory is writable, and explain each quote mark.

**Maps to:** LE 012.1; LPIC-1 103.1; RHCSA "Understand and use essential tools" (shell prompt, command syntax, logging in and switching users).

---

### Chapter 5: Getting Help: Man Pages, Info, and Built-in Documentation

**What you get:** the ability to answer "what does this option do?" with nothing but the machine in front of you, which is also the only help the hands-on exams allow.

- 5.1 Man pages: manual sections, the standard layout (name, synopsis, description, options, examples, see also), searching inside a page and across pages.
- 5.2 Quick usage output: `-h` and `--help`.
- 5.3 `info` documents and the `/usr/share/doc` tree, including README files and sample configuration.
- 5.4 Kernel documentation that ships with kernel sources.
- 5.5 Finding what a command is and where it lives, with `type`, `which` and `whereis`.
- 5.6 Working offline: why the Red Hat exam gives no internet and no notes, and how to rehearse that.
- 5.7 Asking for help well: version numbers, exact error text, a minimal reproducible example, and where communities and mailing lists expect questions.

**Lab:** Using only man pages, answer ten questions (for example, "which option makes `ls` sort by size?") with the network cable unplugged.

**Maps to:** LE 012.2; RHCSA "Locate, read, and use system documentation including man, info, and files in /usr/share/doc."

---

### Chapter 6: Files, Directories, and Paths

**What you get:** confident movement and file work, including the dangerous commands, with habits that prevent the classic disasters.

- 6.1 The idea that nearly everything is a file, and the file types: regular files, directories, symbolic links, device files, sockets and named pipes.
- 6.2 Absolute and relative paths, `/`, `.`, `..`, `~`, `cd`, `cd -` and `pwd`. Home directories and hidden files.
- 6.3 Listing with `ls`: common options, recursive listings, and reading the long format line by line.
- 6.4 Creating, copying, moving and removing: `touch`, `mkdir`, `rmdir`, `cp`, `mv`, `rm`, including recursive copies and removals, and why Linux file names are case sensitive.
- 6.5 Globbing (the shell expanding patterns into file names): simple and advanced wildcard specifications, character sets and braces.
- 6.6 Finding files: `find` by name, type, size and time and acting on results; `locate`, `updatedb` and `/etc/updatedb.conf`; `whereis`, `which` and `type`.
- 6.7 Inspecting files: `file`, `stat`, and the three timestamps.
- 6.8 An inode, in plain terms (the record that stores a file's metadata and where its data lives), and why a file name is separate from the file.
- 6.9 `cpio` and `dd` as copy tools, previewed here and used in Chapters 8 and 34.
- 6.10 Dangerous commands and habits: recursive removal, wildcards plus `rm`, `dd` pointed at the wrong disk, and why undelete is not a plan.

**Lab:** Reorganize a deliberately messy directory tree using only `find` and `mv`, then undo it from a listing you saved first.

**Maps to:** LE 012.3, 012.4; LPIC-1 103.3, 104.7 (finding files); RHCSA "Create, delete, copy, and move files and directories."

---

### Chapter 7: The Filesystem Hierarchy Standard (FHS)

**What you get:** a mental map of the tree, so you can guess where a file lives before you search for it.

```text
/
+-- bin sbin lib   often links into /usr
+-- boot           kernel, initramfs, bootloader
+-- dev            device files (/dev/null, disks)
+-- etc            system-wide configuration
+-- home, root     user data, root's home
+-- proc sys run   live kernel and runtime data
+-- tmp            temporary files
+-- usr            programs, libraries, docs
+-- var            changing data: log, spool, cache
+-- opt srv mnt media   add-ons, served data, mount points
```

- 7.1 What the FHS is and why distributions follow it; static versus variable data, shareable versus local data.
- 7.2 A directory-by-directory tour: `/`, `/bin`, `/sbin`, `/lib`, `/usr` and its subtrees, `/usr/local`, `/etc`, `/var` (`log`, `spool`, `tmp`), `/home`, `/root`, `/boot`, `/dev`, `/proc`, `/sys`, `/run`, `/media`, `/mnt`, `/opt`, `/srv`.
- 7.3 The merged `/usr` layout: check with `ls -ld /bin` on your own system, and see how package queries on current Debian report files under `/usr/bin` even when you typed `/bin`.
- 7.4 Where your own files belong: `/usr/local`, `/opt` and `/srv`, and why you never drop files into `/usr/bin`.
- 7.5 Temporary directories: `/tmp`, `/var/tmp` and the sticky bit that stops users deleting each other's files.
- 7.6 Pseudo-filesystems: `/proc`, `/sys`, `/dev` and `/run` as windows into the running kernel rather than files on disk.
- 7.7 Documentation and example directories.

**Lab:** Classify twenty unfamiliar files by their expected location, then ask the package manager which package owns `/etc/passwd`.

**Maps to:** LPIC-1 104.7; LE 015.4, 014.2.

---

### Chapter 8: Archives and Compression

**What you get:** the ability to bundle, shrink, verify and unpack files, which is half of every backup and every software download.

- 8.1 Archiving versus compressing: one bundles many files into one, the other shrinks bytes. They are separate steps that tools often combine.
- 8.2 `tar`: create, list, extract and append; common options; extracting to another directory; excluding files; preserving permissions and ownership.
- 8.3 Compressors: `gzip`/`gunzip`, `bzip2`/`bunzip2`, `xz`/`unxz`, and ZIP files with `zip` and `unzip`. Trade-offs between speed and size.
- 8.4 Reading compressed text without unpacking it: `zcat`, `bzcat`, `xzcat`.
- 8.5 `cpio` archives and `dd` for raw copies and disk images.
- 8.6 Verifying integrity with `md5sum`, `sha256sum` and `sha512sum`, and why a checksum published beside a download proves little unless the page itself is trusted.

**Lab:** Back up `/etc` three ways (gzip, bzip2, xz), compare sizes and times, and verify one with a checksum.

**Maps to:** LE 013.1; LPIC-1 103.3; RHCSA "Archive, compress, unpack, and uncompress files using tar, gzip, and bzip2."

---

### Chapter 9: Streams, Pipes, and Redirection

**What you get:** the power of small tools joined together, which is the core idea of the Unix command line.

```text
 command A --> stdout --> | --> stdin --> command B
     |                                       |
     +--> stderr (screen)                    +--> stdout --> file
```

- 9.1 The three standard streams: standard input, standard output and standard error, and their file descriptor numbers 0, 1 and 2.
- 9.2 Redirection: `>`, `>>`, `<`, `2>`, `2>&1`, `&>`, and discarding output into `/dev/null`. Why the order of redirections matters. Protecting files from being overwritten.
- 9.3 Pipes: sending one command's output into another's input, and building pipelines step by step.
- 9.4 `tee`: copying a stream to a file and the screen at once.
- 9.5 Using output as arguments: command substitution and `xargs`; handling spaces in file names safely.
- 9.6 Here-documents and here-strings for feeding text into commands.
- 9.7 Named pipes (FIFOs) for connecting unrelated programs.
- 9.8 Common mistakes: reading and writing the same file in one pipeline, forgetting that `sudo` does not carry a redirect, and surprises from output buffering.

**Lab:** Build a pipeline that lists the ten largest files under `/var`, saves the full result to a file, and hides permission errors.

**Maps to:** LE 013.2; LPIC-1 103.4; RHCSA "Use input-output redirection (>, >>, |, 2>, etc.)."

---

### Chapter 10: Processing Text with Filters

**What you get:** a toolbox of small programs that each do one thing to a stream of text, and the skill of snapping them together into reports.

- 10.1 Viewing: `cat`, `head`, `tail` (including following a growing file), `less`.
- 10.2 Selecting pieces: `cut`, `paste`, and joining files on a shared field.
- 10.3 Ordering and counting: `sort` (by field, number, reverse), `uniq`, `wc`.
- 10.4 Transforming characters and layout: `tr`, `nl`, `split`.
- 10.5 Looking at raw bytes: `od`.
- 10.6 Checksums as filters: `md5sum`, `sha256sum`, `sha512sum`.
- 10.7 Reading compressed text in place: `zcat`, `bzcat`, `xzcat`.
- 10.8 Comparing files: `diff` and related tools.
- 10.9 The GNU text utilities as part of the coreutils collection, and why that matters when you read older documentation.
- 10.10 Assembling a log report: parsing, counting and ranking with nothing but filters.

**Lab:** From a sample web access log, produce the top ten requesting addresses and the count of each status code.

**Maps to:** LPIC-1 103.2; LE 013.2.

---

### Chapter 11: Regular Expressions, grep, sed, and awk

**What you get:** pattern matching that finds the needle and edits it in place across thousands of lines. awk is not named in the exam blueprints, but it appears constantly in real scripts, so it is included here and marked as beyond the blueprints.

- 11.1 What a regular expression is. Special characters, character classes, quantifiers, anchors and grouping. Basic versus extended syntax, and the `regex(7)` manual page.
- 11.2 The `grep` family: `grep`, `egrep`, `fgrep`, and `grep -E`; case-insensitive, inverted, counted and recursive searches; showing context lines.
- 11.3 `sed`: substitution, addresses, deleting and printing lines, multiple expressions, and editing a file in place.
- 11.4 `awk` (beyond the blueprints): fields, patterns and actions, `BEGIN` and `END` blocks, variables and arrays.
- 11.5 Using patterns to search the filesystem and file contents, and to delete, change and substitute text.
- 11.6 Locale effects on character ranges and sorting, and how a stray locale breaks a script.

**Lab:** Rewrite every date in a log from `DD/MM/YYYY` to `YYYY-MM-DD` with one `sed` command, then verify with `grep -c`.

**Maps to:** LPIC-1 103.7; LE 013.2; RHCSA "Use grep and regular expressions to analyze text."

---

### Chapter 12: Editing Text: vi/vim, nano, and Friends

**What you get:** the ability to edit any file on any server, even one where `vi` is the only editor installed.

- 12.1 Why learn `vi`: it is on nearly every system. Modes: normal, insert, command-line and visual.
- 12.2 Moving: the `h`, `j`, `k`, `l` keys, word, line and file jumps.
- 12.3 Changing text: insert with `i`, `o`, `a`; delete with `d`, `dd`, `x`; copy with `y`, `yy`; paste with `p`; undo and repeat.
- 12.4 Searching with `/` and `?`, and substituting.
- 12.5 Saving and quitting: `ZZ`, `:w!`, `:q!` and friends.
- 12.6 Vim features: visual selection, split windows, and the configuration file.
- 12.7 Awareness of nano and Emacs.
- 12.8 Setting the default editor with the `EDITOR` variable, and the special-purpose edit commands that depend on it.
- 12.9 Editing config files safely: back up first, validate before reload, and keep a second session open when editing remote access settings.

**Lab:** Complete a one-hour "no mouse, no nano" editing exercise on a sample configuration file, including a deliberate mistake and recovery.

**Maps to:** LPIC-1 103.8; LE 011.4 (vi and nano awareness); RHCSA "Create and edit text files."

---

### Chapter 13: Permissions, Ownership, Links, and ACLs

**What you get:** the ability to read any permission string, predict who can do what, and fix "permission denied" without reaching for `chmod 777`.

- 13.1 The model: owner, group and others, with read, write and execute. What each means on a regular file versus a directory.
- 13.2 `chmod` in symbolic and octal forms, `chown` and `chgrp`.
- 13.3 The `umask` and default permissions for new files.
- 13.4 Special bits: setuid, setgid and the sticky bit. Group-collaboration directories. Security consequences.
- 13.5 Links: hard links versus symbolic links, `ln` and `ln -s`, identifying each with `ls`, copying versus linking, and using links in administration.
- 13.6 Access Control Lists: `getfacl`, `setfacl`, default ACLs and the mask. Checking that the filesystem supports them.
- 13.7 File attributes beyond the blueprints, such as making a file immutable with `chattr`.
- 13.8 Diagnosing permission problems step by step, including the rule that every directory on the path needs execute permission.
- 13.9 Auditing for setuid and setgid files with `find` (the full security treatment is in Chapter 60).

**Lab:** Build a shared project folder for three users where new files automatically belong to the group, and prove with `ls` and `getfacl` that an outsider is blocked.

**Maps to:** LE 015.3, 015.4; LPIC-1 104.5, 104.6; RHCSA (ugo/rwx permissions, hard and soft links, default permissions, diagnosing permission problems); LFCS Users and Groups (ACLs).

---

### Chapter 14: The Shell Environment and Its Startup Files

**What you get:** an understanding of why the same command behaves differently in a login shell, an SSH session and a cron job.

- 14.1 Login versus non-login and interactive versus non-interactive shells.
- 14.2 Startup files and their order: `/etc/profile`, `/etc/bash.bashrc`, `~/.bash_profile`, `~/.bash_login`, `~/.profile`, `~/.bashrc`, `~/.bash_logout`. Reading them with `source` and the dot command.
- 14.3 Setting environment variables such as `PATH` at login or in a new shell; `env`, `export`, `set`, `unset`.
- 14.4 Aliases, shell functions for frequent command sequences, and prompt customization.
- 14.5 Skeleton directories (`/etc/skel`) that give every new account a starting set of files.
- 14.6 Personal versus system-wide profiles, and where administrators place each.
- 14.7 The command search path and how the shell remembers command locations.

**Lab:** Make an SSH login, a console login and a script run each print a different value, then explain exactly which file set it.

**Maps to:** LPIC-1 105.1; LFCS Users and Groups ("Manage personal and system-wide environment profiles"); LE 012.1.

---

### Chapter 15: Shell Scripting

**What you get:** scripts you can trust at 3 a.m., not just ones that work on your laptop.

- 15.1 Anatomy of a script: the shebang line, choosing an interpreter, execute permission, and where scripts should live. Ownership and setuid rules for scripts.
- 15.2 Variables and arguments: `$0`, `$1`, `$@`, `$#`, `$?`; reading input with `read`; quoting rules that prevent word-splitting bugs.
- 15.3 Tests: `test`, `[ ]`, `[[ ]]`, file tests, string and numeric comparisons.
- 15.4 Conditionals: `if`/`elif`/`else`, `case`, and `&&`/`||` chains.
- 15.5 Loops: `for` over lists, globs and counted ranges (`seq`), `while`, `until`, `break` and `continue`.
- 15.6 Command substitution and processing the output of commands inside a script.
- 15.7 Functions and return values; testing success or failure of commands; `exec`.
- 15.8 Robust scripting: `set -e`, `set -u`, `set -o pipefail`, `PIPESTATUS`, `set -x` tracing, `trap`, `declare`, and safe temporary files.
- 15.9 Scripts that mail the superuser when a condition fails.
- 15.10 Portability: standard `sh` syntax versus Bash extensions.
- 15.11 Reading and customizing someone else's script, plus linting tools for catching mistakes before running.
- 15.12 Handling options with `getopts`.

**Lab:** Write a backup script that refuses to run twice at once, logs to the journal, and emails root on failure.

**Maps to:** LE 013.3; LPIC-1 105.2; RHCSA "Create simple shell scripts" (conditionals, loops, script inputs, command output); LFCS "Essential Commands."

---

## PART 2: Users, Privileges, and Processes

### Chapter 16: Users and Groups

**What you get:** the ability to create, change and retire accounts, and to read the files that hold them without guessing what each field means.

- 16.1 The identity model: user IDs (UIDs) and group IDs (GIDs), the root account, standard users, system users, and special-purpose or limited accounts such as service accounts that cannot log in.
- 16.2 The account databases and what every field means: `/etc/passwd`, `/etc/shadow`, `/etc/group`, and the skeleton directory `/etc/skel`. Why password hashes live in a separate, restricted file. Looking up accounts with `getent`.
- 16.3 Account commands: `useradd`, `usermod`, `userdel`, `groupadd`, `groupmod`, `groupdel`, `passwd`; home directory creation and default shells.
- 16.4 Password aging and account lifecycle with `chage`: minimum and maximum age, warnings, expiry and locking.
- 16.5 Primary versus supplementary groups, and why membership changes show up only in new login sessions.
- 16.6 Who is on the system and who was: `id`, `w`, `last`, `wtmpdb last`.
- 16.7 Per-user resource limits, introduced here and covered fully in Chapter 19.
- 16.8 Central accounts: how a system can read users and groups from an LDAP server instead of local files (full treatment in Chapter 52).
- 16.9 Account lifecycle in practice: onboarding, leaving staff, shared-account hazards.

**Lab:** Script the creation of five users with an aging policy, then verify the result with `getent` and `chage -l`.

**Maps to:** LE 015.2; LPIC-1 107.1; RHCSA "Manage users and groups"; LFCS "Users and Groups."

---

### Chapter 17: Elevating Privileges: su and sudo

**What you get:** a working habit of doing the least with the most power, and the skill to grant exactly the rights someone needs.

- 17.1 Why a permanent root session is dangerous, and the principle of least privilege.
- 17.2 `su` and `su -`: what changes between a plain switch and a login switch.
- 17.3 `sudo`: how it decides, `/etc/sudoers` and the drop-in directory, editing safely with `visudo`, rules built from user, host, run-as user and command, aliases, password prompts versus `NOPASSWD` and what each costs in safety, `sudo -l`, and its logging.
- 17.4 Group conventions that grant administrative rights, which differ by distribution family. Check your own.
- 17.5 Restricting and locking the root login.
- 17.6 Administrative access over the network: remote logins with SSH, copying files with `scp`, and running one command as root remotely.
- 17.7 Reviewing who used `sudo` and when.

**Lab:** Give a junior user the right to restart exactly one service and nothing else, then try ten forbidden commands and read the log.

**Maps to:** LE 015.1; LPIC-1 110.1 (basic sudo configuration and usage); RHCSA "Configure privileged access."

---

### Chapter 18: Processes and Job Control

**What you get:** the ability to look at a running system and say what each process is, who owns it, what state it is in, and how to stop it politely or by force.

```text
 fork() -> [Running] <--> [Sleeping]
              |  ^
     SIGSTOP  |  |  SIGCONT
              v  |
           [Stopped]
 exit() -> [Zombie] -> removed when parent collects it
```

- 18.1 A program versus a process; process ID (PID), parent process ID (PPID), owner, environment and open files. A first look at how a process is born: `fork` and `exec`.
- 18.2 Process states: running, sleeping, stopped, zombie. Orphans and daemons.
- 18.3 Looking at processes: `ps` (selecting and sorting what it shows), `pstree`, `top`, `htop` (awareness), `pgrep`, `uptime`, `free`, `watch`, and what lives under `/proc`.
- 18.4 Signals: what a signal is, `kill`, `pkill`, `killall`, and the common ones (terminate, kill, hang-up, stop, continue, interrupt). Why "kill -9" is the last resort, not the first.
- 18.5 Foreground and background jobs: `&`, `jobs`, `bg`, `fg`, and the Ctrl-Z and Ctrl-C keys.
- 18.6 Letting work survive a logout: `nohup`, `screen` and `tmux`.
- 18.7 Finding and stopping processes that hog CPU or memory.
- 18.8 Finding who holds a file or port open: `fuser` and `lsof`.
- 18.9 Processes stuck in uninterruptible sleep and what usually causes them.

**Lab:** Start a runaway process, find it by CPU use, pause it, resume it, then terminate it and confirm no zombie remains.

**Maps to:** LE 014.3; LPIC-1 103.5; RHCSA "Operate running systems" (identify CPU/memory-intensive processes and kill processes); LFCS Operations Deployment (diagnose and manage processes).

---

### Chapter 19: Priorities, Scheduling Policy, and Resource Limits

**What you get:** control over who gets the CPU and how much a single user or service may consume before it hurts everyone else.

- 19.1 What the scheduler decides, the default priority of a new job, and the nice value.
- 19.2 `nice`, `renice`, and watching priority in `ps` and `top`.
- 19.3 Beyond the blueprints, for completeness: real-time scheduling policies, I/O priority and pinning a process to specific CPUs.
- 19.4 Limits on a login session: soft versus hard limits, `ulimit`, and the limits configuration files and directory.
- 19.5 Limits on a service: how systemd unit settings carry per-application constraints.
- 19.6 Control groups as the modern limiting mechanism (full treatment in Chapter 66).
- 19.7 Tuning profiles: choosing and switching a prepared set of performance settings.
- 19.8 What happens when memory runs out: the out-of-memory killer and why limits and swap interact with it.

**Lab:** Cap a test user at 20 processes, show the cap blocking a fork bomb in a safe VM, then lift it.

**Maps to:** LPIC-1 103.6, 110.1; RHCSA "Adjust process scheduling" and "Manage tuning profiles"; LFCS "Configure user resource limits" and "Determine application and service specific constraints."

---

## PART 3: Hardware, Boot, and the Kernel

### Chapter 20: Hardware and Device Access

**What you get:** a picture of how the kernel sees your hardware, and the tools to ask it what it found.

- 20.1 The major parts of a computer: motherboard, processors (x86 and ARM families), memory, power supply, storage, network cards (Ethernet and Wi-Fi) and peripherals. The Raspberry Pi as a small ARM example.
- 20.2 Enabling and disabling integrated peripherals in firmware settings.
- 20.3 Mass storage types and their device names: hard drives, solid-state drives, NVMe drives, `/dev/sd*` and `/dev/nvme*`.
- 20.4 Device files: block versus character devices, `/dev`, and the special pseudo-devices `/dev/null`, `/dev/zero` and `/dev/urandom`.
- 20.5 The kernel's live views of hardware: `/proc`, `/sys` (sysfs) and `/dev`.
- 20.6 Listing hardware: `lspci`, `lsusb`, `lsblk`, and working with USB devices.
- 20.7 `udev`: how device files appear and disappear, rules, `udevadm monitor`, and the conceptual role of `dbus`.
- 20.8 Hardware resources: interrupts, memory regions and who is using them.
- 20.9 Drivers as kernel modules (the details arrive in Chapter 23).

**Lab:** Plug and unplug a USB stick while watching `udevadm monitor` and `dmesg`, then identify its device name and bus path.

**Maps to:** LE 014.2; LPIC-1 101.1; LPIC-2 201.3 (udev); Linux+ "Device management."

---

### Chapter 21: Firmware, Bootloaders, and the Boot Sequence

**What you get:** the ability to explain, step by step, how a powered-off machine becomes a login prompt, so you know where to look when it does not.

```text
 Power on
    |
 Firmware (BIOS or UEFI)   finds a boot device
    |
 Bootloader (GRUB 2, ...)  shows menu, loads files
    |
 Kernel + initramfs        finds hardware, real disk
    |
 init (systemd)            starts services -> target
    |
 Login prompt or desktop
```

- 21.1 Firmware: BIOS versus UEFI, firmware setup screens, and Secure Boot (firmware that refuses to run unsigned boot code) with the role of a "shim" loader.
- 21.2 Where boot code lives: the master boot record, the EFI System Partition (ESP), `efibootmgr`, and booting from NVMe drives.
- 21.3 GRUB Legacy (recognizing it) and GRUB 2: `grub.cfg`, `grub-mkconfig`, `grub-install`, the `/boot` and `/boot/grub` and `/boot/efi` contents, the GRUB shell and menu.
- 21.4 Passing options to the kernel at boot time, and interacting with the boot loader. Backup boot options and alternate boot locations.
- 21.5 Kernel loading and the initramfs hand-off to init.
- 21.6 Reading boot events: `dmesg` and `journalctl` for the current and previous boots.
- 21.7 Modifying the bootloader settings, and interrupting a boot to gain access (and why physical access means control, so loaders need protecting).
- 21.8 Alternate loaders and network booting: SYSLINUX, ISOLINUX, PXELINUX, the Preboot Execution Environment (PXE) for BIOS and UEFI, systemd-boot and U-Boot (awareness).

**Lab:** Add a kernel option at the GRUB menu for a single boot, then make a different option persistent and confirm it in `/proc/cmdline`.

**Maps to:** LPIC-1 101.2, 102.2; LPIC-2 202.2, 202.3; RHCSA "Interrupt the boot process" and "Modify the system bootloader"; Linux+ "Linux basics" (boot process steps).

---

### Chapter 22: Init Systems and systemd Fundamentals

**What you get:** command of the first process on the machine and of the tool you will use daily to start, stop and inspect everything else.

- 22.1 The job of process number 1 and why everything depends on it.
- 22.2 The older world: SysVinit, runlevels, `/etc/inittab`, `/etc/init.d/`, `telinit`, `chkconfig`, `update-rc.d`, and the Linux Standard Base. Awareness of Upstart.
- 22.3 Where the old world ended: systemd stopped supporting SysV service scripts in version 260, and Linux From Scratch 13 builds only systemd. Why the exam objectives still mention SysVinit and how to treat that knowledge as "reading old machines."
- 22.4 Unit types: services, targets, mounts, timers and sockets. Where unit files live: `/usr/lib/systemd/`, `/etc/systemd/` and `/run/systemd/`. `systemd-delta` for seeing local overrides.
- 22.5 `systemctl` daily use: start, stop, restart, reload, enable, disable, status, masking, listing units, and making services start automatically at boot.
- 22.6 Targets (the systemd counterpart of runlevels): the default target, switching targets, booting into a specific target by hand, and single-user, rescue and emergency modes.
- 22.7 Shutdown and reboot: `shutdown`, `systemctl reboot` and `poweroff`, warning logged-in users with `wall`, properly terminating processes, and awareness of `acpid`.
- 22.8 Release cadence and requirements: systemd now targets a release every quarter, and version 260 raised its minimum kernel to 5.10.

**Lab:** Boot a VM into rescue mode from the GRUB menu, change the default target to multi-user, reboot, and confirm.

**Maps to:** LPIC-1 101.2, 101.3; LPIC-2 202.1; LE 014.3; RHCSA "Operate running systems" and "Deploy, configure, and maintain systems"; LFCS Operations Deployment.

---

### Chapter 23: The Kernel: Components, Modules, and Parameters

**What you get:** a working vocabulary of the kernel's pieces, and the ability to load a driver, tune a setting and make it survive a reboot.

- 23.1 What the kernel does, in subsystem terms: scheduling, memory, files, devices, networking and security.
- 23.2 Kernel images: `zImage`, `bzImage`, and compression with xz.
- 23.3 Versions and branches: reading `uname -r`; mainline, stable and long-term kernels, and how current branches are supported (Linux 7.3, plus long-term 6.18, 6.12, 6.6 and 6.1 as of December 2026).
- 23.4 What lives in `/boot` and `/lib/modules/<version>/`.
- 23.5 Modules: `lsmod`, `modinfo`, `modprobe`, `insmod`, `rmmod`, `depmod`, `modules.dep`. Loading and unloading by hand, checking whether a module may be unloaded, learning what parameters it accepts, and configuring the system to load modules by names other than their file names.
- 23.6 Kernel parameters, persistent and non-persistent: at boot on the command line, at runtime through `/proc/sys`, with `sysctl`, and permanently in `/etc/sysctl.conf` and `/etc/sysctl.d/`.
- 23.7 Exploring `/proc` and `/sys` as live control panels.
- 23.8 The kernel ring buffer with `dmesg`.
- 23.9 DKMS: rebuilding third-party modules automatically when the kernel changes.
- 23.10 Kernel documentation shipped with sources.

**Lab:** Change a network parameter with `sysctl`, observe it disappear after a reboot, then persist it properly and prove it survives.

**Maps to:** LPIC-2 201.1, 201.3; LPIC-1 101.1; LFCS "Configure kernel parameters, persistent and non-persistent"; Linux+ "Device management" (kernel modules).

---

### Chapter 24: Compiling and Managing Kernels

**What you get:** the ability to build, install and safely fall back from a custom kernel, which is the clearest way to learn what a kernel is made of.

- 24.1 When to compile your own kernel and when the distribution's kernel is the right answer.
- 24.2 Getting sources from kernel.org: tarballs and PGP signatures, and where sources live under `/usr/src`.
- 24.3 Configuring: `make config`, `menuconfig`, `xconfig`, `gconfig`, `oldconfig`; the `.config` file; cleaning targets such as `mrproper`.
- 24.4 Building: the `all`, `bzImage`, `modules` and `modules_install` targets, and packaging targets such as `rpm-pkg`, `binrpm-pkg` and `deb-pkg`.
- 24.5 Creating an initramfs with `mkinitrd`, `mkinitramfs` or `dracut`.
- 24.6 Installing the kernel and its modules, and making sure the boot manager can find them. Keeping the previous kernel as a fallback.
- 24.7 Out-of-tree modules with DKMS.
- 24.8 Troubleshooting a kernel that will not boot: wrong configuration, missing initramfs support, and changed device names.

**Lab:** Build the current long-term kernel with a trimmed configuration in a VM, boot it from a second menu entry, and keep the old one working.

**Maps to:** LPIC-2 201.2; Linux From Scratch chapters on the kernel (see Chapter 81).

---

### Chapter 25: System Recovery and Rescue

**What you get:** a calm, repeatable method for getting a broken system back, starting from "where in the boot did it stop."

- 25.1 Reading the failure point: firmware, bootloader, kernel, initramfs, init, or a service.
- 25.2 systemd rescue and emergency modes, and single-user access.
- 25.3 Repairing the bootloader: the GRUB shell, regenerating the configuration, reinstalling on BIOS and UEFI systems, `efibootmgr` and the UEFI shell.
- 25.4 Rescue media: booting a live image and entering the installed system with `chroot`.
- 25.5 Filesystem damage at boot: read-only mounts, `fsck` and `xfs_repair`.
- 25.6 Resetting a forgotten administrator password on a system you are authorized to repair.
- 25.7 Retrieving journal data from a rescue system or a filesystem copy.
- 25.8 Recovering from hardware, operating system and filesystem failures: a checklist in order of cost.

**Lab:** Break the bootloader in one VM and a bad `fstab` entry in another, then recover both from rescue media.

**Maps to:** LPIC-2 202.2; LPIC-1 108.2 (journal retrieval); RHCSA "Interrupt the boot process in order to gain access to a system"; LFCS "Recover from hardware, operating system, or filesystem failures"; Linux+ Troubleshooting (boot, mount and repair issues).

---

## PART 4: Storage and Filesystems

### Chapter 26: Disk Layout and Partitioning

**What you get:** the skill of planning how a disk is carved up for a purpose, and of changing it without losing data.

- 26.1 Why partition at all: separating `/`, `/boot`, `/var`, `/home`, the EFI System Partition and swap; tailoring the design to what the machine will do; making sure `/boot` meets the architecture's boot requirements.
- 26.2 Partition table formats: MBR versus GPT, and what each can and cannot do.
- 26.3 Partitioning tools: `fdisk`, `gdisk` and `parted`; listing, creating and deleting partitions on GPT disks.
- 26.4 Preparing a partition for use: `mkfs` and `mkswap` (preview of Chapters 27 and 30).
- 26.5 Adding partitions to a running system non-destructively.
- 26.6 Stable device naming: why `/dev/sdb` can change between boots, and how UUIDs, labels and by-ID paths fix that.
- 26.7 A first look at the Logical Volume Manager as an alternative to fixed partitions (full treatment in Chapter 31).

**Lab:** Add a second virtual disk, create a GPT table with three partitions, and print each partition's UUID.

**Maps to:** LPIC-1 102.1, 104.1; RHCSA "Configure local storage" (list, create and delete partitions on GPT disks); Linux+ Storage management.

---

### Chapter 27: Filesystems: ext4, XFS, Btrfs, VFAT, exFAT, and Others

**What you get:** a clear idea of what a filesystem is and enough comparison knowledge to choose one for a job.

- 27.1 What a filesystem stores: data blocks, metadata, inodes and directories, and what "journaling" (writing intent to a log first, so a crash is recoverable) protects against.
- 27.2 The virtual filesystem layer (VFS): how the kernel makes many different filesystems look the same to programs.
- 27.3 The ext family: ext2, ext3 and ext4, and `mkfs.ext4`.
- 27.4 XFS and its tools.
- 27.5 VFAT and exFAT for removable media and sharing with other systems.
- 27.6 Btrfs: multiple devices in one filesystem, compression, subvolumes and snapshots. Note: Linux 7.3 removed support for version 1 of the Btrfs free-space cache (deprecated since 6.11); older filesystems still work, though possibly more slowly.
- 27.7 ZFS (awareness).
- 27.8 Optical and image filesystems: ISO 9660 and UDF, `mkisofs`, extensions named Joliet, Rock Ridge and El Torito, and awareness of HFS.
- 27.9 Creating filesystems with the `mkfs` family.
- 27.10 Choosing among ext4, XFS and Btrfs by workload.

**Scope note [Unverified]:** the LFCS page lists "Manage and configure the virtual file system" without spelling out its exact scope. This roadmap covers it through the VFS concept above, pseudo-filesystems (Chapter 7), kernel tunables (Chapter 23) and the VFS tour in Chapter 79. Check the current LFCS candidate handbook for exact wording.

**Lab:** Make the same 1 GB volume as ext4, XFS and Btrfs, fill each with small files, and compare space used and creation time.

**Maps to:** LPIC-1 104.1; LPIC-2 203.2, 203.3; RHCSA "Create and configure file systems" (VFAT, ext4, XFS); LFCS Storage ("Create, manage, and troubleshoot filesystems").

---

### Chapter 28: Mounting: mount, fstab, Mount Units, and Automounters

**What you get:** the ability to attach any storage to the tree, permanently and safely, and to recover when a bad entry stops the machine from booting.

- 28.1 Manual mounting and unmounting, and mount options.
- 28.2 Mounting at boot with `/etc/fstab`: what each of its six fields means, identifying filesystems by label or UUID with `blkid` and `lsblk`.
- 28.3 User-mountable removable filesystems and `/media`.
- 28.4 systemd mount units and automount units.
- 28.5 Autofs: the master map `/etc/auto.master`, individual map files, and automounting both device and network filesystems.
- 28.6 Checking what is mounted: `/proc/mounts`, `/etc/mtab` and `sync`.
- 28.7 Adding partitions, logical volumes and swap so that they persist across reboot.
- 28.8 Why a bad `fstab` line can hang a boot, and options that make a mount optional.

**Lab:** Mount a new filesystem by UUID, reboot to prove it persists, then deliberately break the line and recover from the emergency shell.

**Maps to:** LPIC-1 104.3; LPIC-2 203.1, 203.3; RHCSA (mount at boot by UUID or label; autofs); LFCS "Configure filesystem automounters."

---

### Chapter 29: Maintaining Filesystems and Troubleshooting Disk Space

**What you get:** a repeatable answer to "the disk is full" and "the filesystem is corrupt."

- 29.1 Measuring space: `df` and `du`; running out of inodes (file records) while bytes remain; space held by deleted files that a process still has open.
- 29.2 Checking and repairing: `fsck`, `e2fsck`; `mke2fs`, `tune2fs`, `dumpe2fs` and `debugfs` for ext filesystems.
- 29.3 XFS maintenance: `xfs_info`, `xfs_repair`, `xfs_fsr`, `xfs_db`, `xfsdump` and `xfsrestore`.
- 29.4 Btrfs maintenance: subvolumes, snapshots and conversion with `btrfs-convert`.
- 29.5 Disk health: SMART monitoring with `smartd` and `smartctl`.
- 29.6 A diagnosis order for disk-space incidents, from biggest directory to open-but-deleted files.

**Lab:** Fill a volume to 100% with one deleted-but-open file, find it with `lsof`, and free the space without a reboot.

**Maps to:** LPIC-1 104.2; LPIC-2 203.2; LFCS Essential Commands ("Troubleshoot diskspace issues").

---

### Chapter 30: Swap and Memory Management

**What you get:** a clear model of where memory goes, and the ability to add or tune swap.

- 30.1 Physical memory versus virtual memory, pages, and the page cache that makes "free memory" look smaller than it really is. Reading the output of `free`.
- 30.2 Swap partitions and swap files: `mkswap`, `swapon`, `swapoff`, priorities, and entries in `fstab`.
- 30.3 Sizing swap and tuning how eagerly the kernel uses it.
- 30.4 Memory pressure and the out-of-memory killer.
- 30.5 Seeing memory use per process.

**Lab:** Add a swap file to a running VM, make it persistent, then exhaust memory in a controlled way and watch the kernel's response in the journal.

**Maps to:** LPIC-1 102.1, 104.1; LPIC-2 203.1; LFCS "Configure and manage swap space"; RHCSA ("Add ... swap to a system non-destructively").

---

### Chapter 31: Logical Volume Manager (LVM)

**What you get:** storage that grows and shrinks like a pool, not like a concrete slab.

```text
 disk1 part    disk2 part       physical volumes (PV)
      \           /
     [ volume group vg0 ]       pooled space (VG)
        /          \
  [ lv_root ]    [ lv_data ]    logical volumes (LV)
       |              |
     ext4            XFS        filesystems
```

- 31.1 Why LVM exists and its three layers: physical volumes, volume groups and logical volumes.
- 31.2 Creating, renaming and removing each layer; reading `pvs`, `vgs` and `lvs`.
- 31.3 Extending and resizing logical volumes together with their filesystems, and which filesystems can shrink.
- 31.4 Snapshots: creating, maintaining and reverting.
- 31.5 Activating volume groups, `/dev/mapper`, and `lvm.conf`.
- 31.6 Moving data off a failing disk while the system runs.
- 31.7 Mounting logical volumes at boot by UUID.

**Lab:** Extend a mounted logical volume by adding a second disk to its group, without unmounting.

**Maps to:** LPIC-1 102.1; LPIC-2 204.3; RHCSA (physical volumes, volume groups, logical volumes, extending logical volumes); LFCS "Configure and manage LVM storage"; Linux+ Storage management.

---

### Chapter 32: Software RAID and Advanced Storage Devices

**What you get:** redundancy and performance options for disks, plus awareness of the larger storage ecosystem.

- 32.1 RAID concepts: striping, mirroring and parity; RAID levels 0, 1 and 5.
- 32.2 Linux software RAID with `mdadm`: `mdadm.conf`, `/proc/mdstat`, partition type `0xFD`, creating arrays, failing and replacing a disk.
- 32.3 Adjusting storage device access: `hdparm` and `sdparm`, NVMe tools, solid-state drive support (AHCI and NVMe), `fstrim`, and relevant `sysctl` settings. Interrupts and who uses them.
- 32.4 iSCSI (disks over a network): `iscsiadm`, `iscsid`, its configuration, `scsi_id`, WWIDs, WWNs and LUN numbers. Awareness of storage area networks, AoE and FCoE.
- 32.5 Disk encryption with dm-crypt and LUKS, using `cryptsetup` (basic feature knowledge here; full treatment in Chapter 62).
- 32.6 Filesystem quotas (beyond the current blueprint, noted by LPI as a candidate for future inclusion).
- 32.7 Monitoring storage performance (full treatment in Chapter 72).

**Lab:** Build a three-disk RAID 5 array in a VM, pull one virtual disk, and rebuild.

**Maps to:** LPIC-2 204.1, 204.2, 203.3; LFCS "Monitor storage performance"; Linux+ Storage management (RAID).

---

### Chapter 33: Remote Filesystems and Network Block Devices

**What you get:** the ability to use storage that lives on another machine, and to tell file-level sharing from block-level sharing.

- 33.1 File-level versus block-level network storage.
- 33.2 NFS as a client: mounting, unmounting, mount options, entries in `fstab`; awareness of version differences.
- 33.3 SMB/CIFS shares as a client: `mount.cifs`, credentials files, and mapping Windows user names.
- 33.4 Block devices over the network: iSCSI as a client (Chapter 32) and awareness of network block devices.
- 33.5 Automounting remote shares with autofs (Chapter 28).
- 33.6 Troubleshooting: stale mounts, firewalls, unreachable servers, and `rpcinfo` and `showmount`.

**Lab:** Mount an NFS export and an SMB share from a second VM, with the NFS mount set up through autofs.

**Maps to:** LFCS Storage ("Use remote filesystems and network block devices"); RHCSA "Mount and unmount network file systems using NFS" and "Configure autofs"; LPIC-2 209.1, 209.2 (client side); Linux+ network mounts.

---

### Chapter 34: Backup and Restore

**What you get:** a backup you have actually restored from, which is the only kind that counts.

- 34.1 What must be backed up: configuration, user data, application data, and what can simply be rebuilt.
- 34.2 Backup media and their trade-offs: tape (`/dev/st*`, `/dev/nst*`, `mt`), optical, disk and others.
- 34.3 Tools: `tar`, `cpio`, `dd` and `rsync`; full, incremental and differential backups; partial and manual backups.
- 34.4 Awareness of network backup solutions: Amanda, Bacula, Bareos and BackupPC.
- 34.5 Verifying backup integrity and restoring partially or fully.
- 34.6 Consistency: backing up a running database without catching it half-written.
- 34.7 Using LVM and Btrfs snapshots to freeze a view of data during a backup.
- 34.8 Automating and encrypting backups; data recovery from damaged media.

**Lab:** Back up a service's data nightly with `rsync` into a rotating set of directories, delete the original, and restore it from backup within five minutes.

**Maps to:** LPIC-2 206.2; Linux+ "Backups and restores"; RHCSA essential tools (archiving).

---

## PART 5: Software Management

### Chapter 35: Shared Libraries and Dynamic Linking

**What you get:** the ability to diagnose "error while loading shared libraries," one of the most common reasons a program refuses to start.

- 35.1 What a library is; static versus shared libraries and why shared ones save memory and disk.
- 35.2 Typical library locations and how the loader finds them.
- 35.3 `ldd` to list a program's dependencies; `ldconfig`; `/etc/ld.so.conf`; the `LD_LIBRARY_PATH` variable and why using it casually is risky.
- 35.4 Library versions and compatibility; diagnosing missing and mismatched libraries.
- 35.5 The C library as the shared base of nearly everything.

**Lab:** Break a program by moving one of its libraries, diagnose with `ldd`, and fix it three different ways.

**Maps to:** LPIC-1 102.3.

---

### Chapter 36: Debian Package Management

**What you get:** all the everyday and investigative package tasks on Debian-family systems.

- 36.1 What is inside a package: files, metadata, dependencies and maintainer scripts.
- 36.2 `dpkg`: install, upgrade, remove and purge; querying contents, status and owning package; `dpkg-reconfigure`.
- 36.3 `apt`, `apt-get` and `apt-cache`: the sources list, update versus upgrade, searching, showing details and resolving dependencies.
- 36.4 Finding which package provides a file or library, whether installed or not.
- 36.5 Verifying package integrity and reading installation status.
- 36.6 Repositories, mirrors and signing keys.
- 36.7 How the merged `/usr` layout changes the answers you get from file-ownership queries (see Chapter 7).

**Lab:** Find which package supplies `/usr/bin/ls`, list everything that package installs, and verify its files are unmodified.

**Maps to:** LPIC-1 102.4; LE 011.2 (`dpkg`, `apt-get`, `apt`).

---

### Chapter 37: RPM, DNF, Zypper, Flatpak, and apk

**What you get:** the same everyday and investigative skills on Red Hat, SUSE and Alpine families, plus Flatpak, the cross-distribution package system newly named in the Red Hat objectives.

- 37.1 The RPM package: install, reinstall, upgrade and remove; querying package information, files and dependencies; verifying signatures and file integrity; determining which package a file belongs to; `rpm2cpio`.
- 37.2 YUM and DNF: `/etc/yum.conf`, `/etc/yum.repos.d/`, repository definitions; the move to DNF and the newer DNF5 generation on recent distributions.
- 37.3 Zypper on SUSE systems.
- 37.4 Configuring access to RPM repositories: Red Hat's content delivery network, a remote repository, and a repository on the local filesystem. Installing and updating from each.
- 37.5 Flatpak: configuring repositories, installing and removing packages.
- 37.6 `apk` on Alpine Linux.
- 37.7 Package manager Rosetta stone: equivalent commands across `apt`, `dnf`, `zypper` and `apk`.

**Lab:** Create a local RPM repository on disk, point a client at it, install a package, and verify its signature and files.

**Maps to:** LPIC-1 102.5; LE 011.2; RHCSA "Manage software" and the "install and update packages" objective; LFCS "Search for, install, validate, and maintain software packages or repositories"; Linux+ Software management.

---

### Chapter 38: Building Software from Source

**What you get:** the ability to compile a program when no package exists, and the discipline to keep such installs tidy.

- 38.1 When building from source is justified, and what you give up: automatic updates and clean removal.
- 38.2 Unpacking sources with the archive and compression tools; where sources conventionally live; verifying signatures and checksums.
- 38.3 The classic sequence: `configure` with its parameters, `make`, `make install` and `install`; `uname` for architecture; applying a `patch`.
- 38.4 Build dependencies: compilers, linkers, headers and libraries.
- 38.5 Installing into `/usr/local` or `/opt` so it never collides with packages; tracking and removing what you installed.
- 38.6 Modern build tools you will meet, such as Meson.

**Lab:** Build a small open source tool into `/opt` with a custom prefix, run it, then remove every file it installed.

**Maps to:** LPIC-2 206.1.

---

## PART 6: Networking

### Chapter 39: Networking Fundamentals: TCP/IP

**What you get:** the mental model of how two machines find and talk to each other, which every later network chapter assumes.

```text
 Host A --- switch --- router --- Internet --- router --- Host B
  app > TCP > IP > Ethernet           Ethernet > IP > TCP > app
```

- 39.1 The layers of communication: link, internet, transport and application; frames and packets.
- 39.2 IPv4 addresses ("dotted quads"), network masks, CIDR notation (writing a mask as a slash number), subnetting, and private versus public addresses.
- 39.3 IPv6: its major differences from IPv4, address types such as link-local and unique local, and basic features.
- 39.4 TCP, UDP and ICMP: reliability, speed, and what each is used for.
- 39.5 Common ports and services, with the numbers every administrator should know on sight: 20, 21, 22, 23, 25, 53, 80, 110, 123, 139, 143, 161, 162, 389, 443, 465, 514, 636, 993 and 995; and `/etc/services`.
- 39.6 Ethernet, switches, routers and gateways; the ARP mapping of addresses to hardware addresses.
- 39.7 How the Internet fits together at a high level: your network, routers and your provider.
- 39.8 Automatic address assignment: DHCP, SLAAC and DHCPv6, named here and configured later.

**Lab:** Given the address block 10.20.30.0/22, list its range, broadcast address and how many hosts fit, then check your answer with a tool.

**Maps to:** LPIC-1 109.1; LE 014.4.

---

### Chapter 40: Configuring Network Interfaces

**What you get:** a working, persistent network configuration on any current Linux system, and the vocabulary to read older ones.

- 40.1 Who configures the network at boot: NetworkManager, systemd-networkd, and older distribution scripts.
- 40.2 Querying the current state: `ip addr show`, `ip route show`, the IPv6 forms, `ss` and `hostname`.
- 40.3 NetworkManager: `nmcli` for connections and devices, `nmtui` for a text menu, wired and Wi-Fi setups.
- 40.4 Awareness of systemd-networkd; the older world of `ifup` and `ifdown`, `/etc/network/` and `/etc/sysconfig/network-scripts/`.
- 40.5 Static IPv4 and IPv6 addresses; the hostname and `hostnamectl`; `/etc/hostname` and `/etc/hosts`.
- 40.6 Making settings persist and start at boot.
- 40.7 Wireless basics: `iw`, `iwconfig`, `iwlist`.
- 40.8 Legacy `net-tools` commands (`ifconfig`, `route`, `netstat`, `arp`), kept so you can read old documentation. LPI's own notes plan to retire them from the exam.
- 40.9 Multi-homed machines: more than one network interface.

**Lab:** Give a VM a static dual-stack address with `nmcli`, reboot, and prove it persisted with `ip`.

**Maps to:** LPIC-1 109.2, 109.3; LPIC-2 205.1; LE 014.4; RHCSA "Manage basic networking"; LFCS "Configure IPv4 and IPv6 networking and hostname resolution"; Linux+ Network configuration.

---

### Chapter 41: Name Resolution and the DNS Client

**What you get:** the ability to say exactly how a machine turns a name into an address and to debug it when it does not.

- 41.1 The path from name to address, step by step.
- 41.2 The three files: `/etc/hosts`, `/etc/nsswitch.conf` (which source is asked first) and `/etc/resolv.conf`.
- 41.3 Querying: `host`, `dig`, `nslookup`, and `getent`, which asks the same way programs do.
- 41.4 `systemd-resolved` and `resolvectl`.
- 41.5 Common record types: address, mail exchanger, name server, alias, text and reverse-pointer records.
- 41.6 Changing the order in which resolution happens; debugging resolution errors.

**Lab:** Make one name resolve differently via `/etc/hosts` and via DNS, then show with `getent` and `dig` which one wins and why.

**Maps to:** LPIC-1 109.4; LE 014.4; RHCSA "Configure hostname resolution."

---

### Chapter 42: Routing, Bridges, and Bonding

**What you get:** the ability to direct traffic between networks and to combine or connect interfaces.

- 42.1 The routing table, default gateway, and reading `ip route`.
- 42.2 Static routes, and making them persistent.
- 42.3 IP forwarding: turning a Linux host into a router, and the kernel setting behind it.
- 42.4 Bridge devices: virtual switches used by virtual machines and containers.
- 42.5 Bonding: combining network cards for failover or bandwidth, and the modes it offers.
- 42.6 IPv6 routing and automatic configuration.
- 42.7 Neighbor and ARP tables.

**Lab:** Build a three-VM chain (client, router, server) with static routes and forwarding, and prove the client reaches the server.

**Maps to:** LFCS Networking ("Configure static routing"; "Configure bridge and bonding devices"); LPIC-2 205.2, 212.1; Linux+ Network configuration.

---

### Chapter 43: Network Troubleshooting and Monitoring

**What you get:** a repeatable method that finds network faults layer by layer instead of by luck.

- 43.1 The ladder: link up, address, gateway, route, name, port, application.
- 43.2 Reachability and path tools: `ping`, `ping6`, `traceroute`, `tracepath`, `mtr`.
- 43.3 What is listening and who is connected: `ss`, legacy `netstat`, `lsof -i`.
- 43.4 `nc` (netcat) for testing any port by hand; `nmap` for scanning; `tcpdump` for watching packets.
- 43.5 Where the evidence lives: configuration file locations, access restriction files, the log files and the journal, and `dmesg`. How NetworkManager changes where settings live.
- 43.6 Measuring traffic and bandwidth (full treatment in Chapter 72).
- 43.7 When the firewall is the culprit, and how to prove it.

**Lab:** A VM has three planted network faults. Find each using the ladder and record the single command that exposed it.

**Maps to:** LPIC-1 109.3; LPIC-2 205.2, 205.3; LFCS "Monitor and troubleshoot networking"; Linux+ Troubleshooting (networking).

---

### Chapter 44: Time Synchronization

**What you get:** clocks that agree, which matters more than it sounds, since logs, certificates and distributed systems all break when time drifts.

- 44.1 Why accurate time matters; the hardware clock versus the system clock; why the hardware clock is kept in UTC.
- 44.2 Setting and reading time: `date`, `hwclock`, `timedatectl`, and time zones.
- 44.3 NTP concepts: servers, stratum and polling; the public `pool.ntp.org` service.
- 44.4 Chrony (`/etc/chrony.conf`, `chronyc`) and the older `ntpd` (`/etc/ntp.conf`, `ntpq` awareness).
- 44.5 Configuring a client to use time servers, and verifying it.
- 44.6 Troubleshooting drift, including virtual machine clocks.

**Lab:** Skew a VM clock by 10 minutes, then bring it back with the time service and log how long it took.

**Maps to:** LPIC-1 108.1; RHCSA "Configure time service clients"; LFCS "Set and synchronize system time using time servers."

---

### Chapter 45: Packet Filtering, Firewalls, and NAT

**What you get:** the ability to decide which traffic enters, leaves and crosses a Linux host, and to rewrite addresses when needed.

```text
 packet in -> PREROUTING -> routing decision
                             |-> INPUT -> local program
                             |-> FORWARD -> POSTROUTING -> out
 local program -> OUTPUT -> POSTROUTING -> out
```

- 45.1 What packet filtering does: tables, chains and rules; accepting and dropping by source, destination, protocol and port.
- 45.2 `iptables` and `ip6tables`: listing, writing, saving and reloading rules.
- 45.3 `nftables`, the newer framework.
- 45.4 `firewalld`: zones, `firewall-cmd`, runtime versus permanent settings; restricting network access with it. UFW as a simpler front end.
- 45.5 NAT and masquerading, IP forwarding and port redirection.
- 45.6 Private address ranges, unique local and link-local IPv6 addresses.
- 45.7 Averting simple attacks: limiting connection rates and blocking bad sources.
- 45.8 Testing safely: a timed rollback so a mistake does not lock you out.

**Lab:** Turn a VM into a gateway with NAT, forward one external port to an internal web server, and block everything else.

**Maps to:** LPIC-2 212.1; RHCSA "Restrict network access using firewalld and firewall-cmd" and "Manage security"; LFCS "Configure packet filtering, port redirection, and NAT"; Linux+ Security (firewalls).

---

### Chapter 46: OpenSSH and Secure Remote Access

**What you get:** secure, key-based remote work and a server configured so that one typo cannot lock you out.

- 46.1 How SSH works: client, server, host keys and the `known_hosts` file.
- 46.2 Key-based authentication: `ssh-keygen`, key types, `ssh-agent`, `ssh-add`, `authorized_keys`, passphrases.
- 46.3 Server configuration in `/etc/ssh/sshd_config`: root login, public-key and password authentication, restricting users. Keeping a second session open while changing settings.
- 46.4 Secure file transfer: `scp`, `sftp`, `rsync` over SSH.
- 46.5 Tunnels: local, remote and dynamic port forwarding, including X11 forwarding.
- 46.6 The client configuration file and per-host settings.
- 46.7 Hardening: disabling passwords, restricting access, multi-factor authentication.
- 46.8 Troubleshooting with verbose output and server logs.

**Lab:** Configure key-only login, disable root login, and prove each change from a second machine.

**Maps to:** LE 015.1; LPIC-1 110.3; LPIC-2 212.3; RHCSA "Access remote systems using SSH" and "Configure key-based authentication for SSH"; LFCS "Configure the OpenSSH server and client."

---

### Chapter 47: Network Servers I: DNS with BIND

**What you get:** a name server you can both run and defend.

- 47.1 Server roles: authoritative versus recursive caching. BIND 9 configuration files, the zone file location, reloading, logging; `named-checkconf` and `rndc`.
- 47.2 Zones: forward and reverse; resource records; adding hosts; delegating a zone; `named-checkzone`, `named-compilezone`; the master file format.
- 47.3 Securing a server: running as a non-root user, chroot jails, split configurations with forwarders, transaction signatures (TSIG), and awareness of DNSSEC and DANE with their tools.
- 47.4 Awareness of alternatives: dnsmasq, djbdns, PowerDNS and unbound.
- 47.5 Testing and troubleshooting with `dig`.

**Lab:** Host a forward and a reverse zone for a lab network, delegate a sub-zone, and resolve everything from a client.

**Maps to:** LPIC-2 207.1, 207.2, 207.3.

---

### Chapter 48: Network Servers II: DHCP and IPv6 Router Advertisements

**What you get:** automatic network configuration for a whole lab or office.

- 48.1 How a DHCP exchange works, step by step.
- 48.2 DHCP server configuration: subnets, dynamic ranges, default and per-client options, static hosts and BOOTP hosts; lease files; the relay agent; reading logs in syslog or the journal.
- 48.3 IPv6 automatic configuration: DHCPv6 and router advertisements with `radvd`.
- 48.4 DHCP and network boot (PXE) working together.

**Lab:** Serve addresses to two clients, pin one to a fixed address, and watch the lease exchange in the journal.

**Maps to:** LPIC-2 210.1; LE 014.4 (DHCP, SLAAC, DHCPv6 on the client side).

---

### Chapter 49: Web Servers, Reverse Proxies, Load Balancers, and TLS Certificates

**What you get:** a secure web front end, and the ability to inspect and renew the certificates that protect it.

- 49.1 Apache 2.4: configuration files, virtual hosts with and without dedicated IP addresses, access and error logs, access restriction and `.htaccess`, client authentication, limits on servers and clients, scripting modules such as PHP, redirects, `apachectl`.
- 49.2 HTTPS: private keys, certificate signing requests, self-signed and CA-issued certificates, intermediate certificates, SNI (several names on one address), and turning off insecure protocols and ciphers. Automated certificate issuance with Let's Encrypt, which LPI lists as a likely future topic.
- 49.3 Nginx as a web server and reverse proxy.
- 49.4 Load balancing: spreading requests across servers, health checks, and dedicated balancer software such as HAProxy.
- 49.5 Squid as a caching proxy: access control lists, authentication.
- 49.6 Working with certificates day to day: inspecting a certificate with `openssl`, checking the chain and expiry dates, and monitoring for upcoming expiry.

**Lab:** Put Nginx in front of two Apache back ends with HTTPS, then expire a certificate on purpose and detect it with a script.

**Maps to:** LPIC-2 208.1, 208.2, 208.3, 208.4; LFCS Networking ("Implement reverse proxies and load balancers") and Essential Commands ("Work with SSL certificates"); Linux+ Cryptography (certificates).

---

### Chapter 50: File-Sharing Servers: Samba, NFS, and FTP

**What you get:** a file server that Windows, macOS and Linux clients can all reach.

- 50.1 Samba 4: standalone server versus Active Directory member; share configuration; user-level, share-level and AD security; the daemons `smbd`, `nmbd` and `winbindd`; tools `smbclient`, `smbstatus`, `smbpasswd`, `testparm`, `samba-tool`, `net`; mapping Windows user names; printer shares; logs and troubleshooting.
- 50.2 NFS server: `/etc/exports`, `exportfs`, restricting by host or subnet, server and client mount options, `showmount`, `nfsstat`, `rpcinfo`, TCP wrappers, and awareness of NFSv4.
- 50.3 The in-kernel SMB server (`ksmbd`): awareness that Linux 7.3 added Apple Time Machine support, per-share SMB3 encryption and more.
- 50.4 FTP servers: vsftpd and Pure-FTPd, awareness of ProFTPd, active versus passive connections, and precautions for anonymous uploads.

**Lab:** Share one directory over NFS and SMB with different permissions per protocol, and test from Linux and from a second operating system.

**Maps to:** LPIC-2 209.1, 209.2, 212.2.

---

### Chapter 51: Mail Services

**What you get:** an understanding of how email moves, and a working server.

- 51.1 The cast: a mail transfer agent (MTA) moves mail between servers; a mail delivery agent puts it in a mailbox; a mail client reads it. SMTP in outline.
- 51.2 Client-host basics: aliases, forwarding with `~/.forward`, `newaliases`, `mail`, `mailq`, and the `sendmail` compatibility commands. Awareness of Postfix, Sendmail and Exim.
- 51.3 Postfix: configuration files, queue directories, basic TLS, aliases, virtual domains, quotas, internal relays, monitoring and logs.
- 51.4 Filtering and sorting delivered mail with Sieve (conditions, and actions such as keep, file into, redirect, reject, discard and stop; the vacation extension); awareness of procmail.
- 51.5 Mailbox access: Dovecot for IMAP and POP3, basic TLS, `doveconf` and `doveadm`; awareness of Courier.

**Lab:** Send mail locally, alias it, forward it to a second server, and filter one sender into a folder.

**Maps to:** LPIC-1 108.3; LPIC-2 211.1, 211.2, 211.3.

---

### Chapter 52: Directory Services: LDAP, SSSD, and Kerberos

**What you get:** centralized accounts: one login for many machines.

- 52.1 What a directory is; LDAP vocabulary: distinguished names, entries, attributes, object classes, schemas.
- 52.2 LDAP client tools: `ldapsearch`, `ldapadd`, `ldapdelete`, `ldappasswd`.
- 52.3 OpenLDAP server: `slapd`, its directory-based configuration, LDIF files, `slapadd`, `slapcat`, `slapindex`, access control, change operations, log levels.
- 52.4 Making a Linux system use LDAP users and groups: `nsswitch.conf`, PAM, SSSD and its configuration.
- 52.5 Kerberos in outline: realms, tickets and why clock accuracy matters.

**Lab:** Stand up an LDAP directory, add three users, and log into a second VM with one of them.

**Maps to:** LPIC-2 210.2, 210.3, 210.4; LFCS Users and Groups ("Configure the system to use LDAP user and group accounts"); Linux+ Security (PAM, LDAP, Kerberos).

---

### Chapter 53: Virtual Private Networks

**What you get:** private links across public networks, and the judgement to pick the simplest tool for the job.

- 53.1 What a VPN does: remote-access versus site-to-site designs.
- 53.2 OpenVPN: configuration under `/etc/openvpn/`, keys and certificates, server and client files, point-to-point and site-to-site links.
- 53.3 WireGuard, beyond the blueprints, as the modern alternative to compare against.
- 53.4 SSH tunnels as the smallest possible VPN (Chapter 46).
- 53.5 Routing and firewall interplay; common failures such as packet size mismatches and NAT surprises.

**Lab:** Join two lab networks over a tunnel and prove a host in one can reach a host in the other.

**Maps to:** LPIC-2 212.5.

---

## PART 7: Operating a Running System

### Chapter 54: Services with systemd in Depth

**What you get:** the ability to write a service from scratch, bend an existing one without editing vendor files, and diagnose one that will not start.

- 54.1 Anatomy of a service unit: the Unit, Service and Install sections; start commands, service types, restart policy, running user, environment.
- 54.2 Dependencies and ordering: what starts before, after and together.
- 54.3 Creating, configuring and troubleshooting services; drop-in overrides that survive package updates; reloading the manager after edits.
- 54.4 Socket activation: starting a service only when a connection arrives, and its role as the replacement for older "super-server" programs.
- 54.5 Application and service constraints: memory, CPU and file-handle limits set per unit.
- 54.6 Diagnosis: `systemctl status`, `journalctl -u`, failed-unit lists, and boot-time analysis.
- 54.7 Starting, stopping and checking network services, and making them start at boot.
- 54.8 Newer features arriving in recent releases (such as the varlink service registry in version 260) and how to keep up with release notes.

**Lab:** Write a service for a small script, make it restart on failure with a limit, constrain its memory, and prove each behavior.

**Maps to:** LFCS Essential Commands ("Create, configure, and troubleshoot services"; "Determine application and service specific constraints"); RHCSA "Start and stop services and configure services to start automatically at boot"; Linux+ Services and User Management.

---

### Chapter 55: Scheduling: cron, at, and systemd Timers

**What you get:** the right scheduler for each job, and protection from the traps every scheduled job eventually hits.

- 55.1 cron: the five time fields; user tables in `/var/spool/cron/`; system tables in `/etc/crontab` and `/etc/cron.d`; the hourly, daily, weekly and monthly directories; allowing and denying users.
- 55.2 `at` for one-time jobs: `at`, `atq`, `atrm`, and the allow and deny files.
- 55.3 systemd timers: calendar timers and timers relative to boot; a timer paired with a service; listing timers; one-off jobs with `systemd-run`.
- 55.4 Choosing among them.
- 55.5 Traps: a minimal environment, time zones and daylight saving changes, overlapping runs, lost output, and a job running twice when several servers each carry the same schedule.

**Lab:** Convert a cron job to a systemd timer, add a lock so two runs never overlap, and compare how each logs.

**Maps to:** LPIC-1 107.2; RHCSA "Schedule tasks using at, cron and systemd timer units"; LFCS "Manage or schedule jobs for executing commands"; Linux+ Process control.

---

### Chapter 56: Logging: rsyslog, the Journal, logrotate, and Login Messages

**What you get:** the ability to find the line that explains any event, and to keep logs from filling the disk.

- 56.1 Where messages come from: the kernel, services and applications, and the layout of `/var/log`.
- 56.2 rsyslog: facilities, priorities and actions; its configuration; sending logs to, and receiving logs as, a central server; `logger`; how it works alongside the journal. Awareness of syslog and syslog-ng.
- 56.3 The systemd journal: `journalctl` filters by time, unit, priority and boot; persistent storage and its size; vacuuming old data; `systemd-cat`; retrieving a journal from a rescue system; preserving journals across reboots.
- 56.4 `logrotate`: its configuration and drop-ins.
- 56.5 Kernel messages in `dmesg`.
- 56.6 Login and maintenance messages: `/etc/issue`, `/etc/issue.net`, `/etc/motd` and `wall`.
- 56.7 Locating and interpreting the right log for each kind of problem.
- 56.8 Audit logs in outline (Chapter 64) and keeping logs trustworthy.

**Lab:** Make the journal persistent, ship it to a second server through rsyslog, and rotate a noisy application log.

**Maps to:** LPIC-1 108.2; LPIC-2 206.3; LE 014.3; RHCSA ("Locate and interpret system log files and journals"; "Preserve system journals"); LFCS "Monitor and troubleshoot system performance and services"; Linux+ Troubleshooting (monitoring, logs).

---

### Chapter 57: Localization and Internationalization

**What you get:** a system that speaks the right language and handles text and time correctly, and scripts that do not break when the locale changes.

- 57.1 The locale: language, date and number formats, and sort order. `LANG`, the `LC_*` categories, `LC_ALL`, and the `locale` command.
- 57.2 Character encodings: ASCII, ISO-8859, Unicode and UTF-8; converting with `iconv`.
- 57.3 Time zones: `/etc/timezone`, `/etc/localtime`, `/usr/share/zoneinfo`, `TZ`, `tzselect`, `timedatectl`.
- 57.4 Why scripts set `LANG=C` to get predictable output.
- 57.5 Keyboard layouts (continued in Chapter 59).

**Lab:** Make a script give different output under two locales, then pin it with `LANG=C`.

**Maps to:** LPIC-1 107.3.

---

### Chapter 58: Printing with CUPS

**What you get:** printers that work on a network, and a queue you can unstick.

- 58.1 What CUPS is and how it models printers and queues.
- 58.2 Basic configuration for local and remote printers; the `/etc/cups/` directory.
- 58.3 Managing user print queues and jobs; adding and removing jobs; the legacy LPD interface (`lpr`, `lprm`, `lpq`).
- 58.4 Troubleshooting general printing problems.

**Lab:** Add a virtual PDF printer, submit and cancel jobs, and read the error log for a deliberate failure.

**Maps to:** LPIC-1 108.4.

---

## PART 8: Graphical Linux

### Chapter 59: X11, Wayland, Desktop Environments, Remote Desktops, and Accessibility

**What you get:** an understanding of how a graphical session is built from separate pieces, and of how to reach one from far away.

- 59.1 The X11 architecture: server and clients, the display variable, and the configuration file and its drop-in directory. Overriding specific settings such as the keyboard layout. The session error log.
- 59.2 Controlling access to the X server: `xhost`, `xauth`, and displaying applications from remote systems.
- 59.3 Display managers, window managers and desktop environments: KDE, GNOME, Xfce, and newer environments such as COSMIC.
- 59.4 Awareness of Wayland, the newer display protocol.
- 59.5 Remote desktop protocols: XDMCP, VNC, Spice and RDP.
- 59.6 Accessibility: visual settings and high-contrast themes, screen readers, braille displays, magnifiers, on-screen keyboards, sticky, repeat, slow, bounce and toggle keys, mouse keys, gestures and voice recognition.
- 59.7 Graphics drivers as kernel features, and what the kernel's graphics subsystem does.

**Lab:** Run a graphical application on a headless server and display it on your laptop over an SSH tunnel.

**Maps to:** LPIC-1 106.1, 106.2, 106.3; LE 011.2 (desktop applications).

---

## PART 9: Security

### Chapter 60: Security Foundations and Host Hardening

**What you get:** a shortlist of checks that makes a default install measurably harder to attack.

- 60.1 Thinking like a defender: assets, attackers, attack surface; defense in depth; least privilege.
- 60.2 Auditing a system: files with setuid or setgid set, password settings and aging, open ports found with `nmap`, `netstat` and `ss`, login limits, and who has logged in (`who`, `w`, `last`).
- 60.3 Basic host security: shadow passwords, turning off network services that are not in use, and TCP wrappers (`/etc/hosts.allow` and `/etc/hosts.deny`), which LPI plans to retire. Super-server configuration and socket units. The `/etc/nologin` file.
- 60.4 Account protections: password policies, restricted shells, multi-factor authentication.
- 60.5 Applying updates and security patches, and following security advisories.
- 60.6 Securing remote access (Chapter 46) and privilege (Chapter 17) as part of one plan.
- 60.7 Secure handling of credentials and secrets, and of data in transit and at rest.

**Lab:** Run a hardening checklist on a fresh VM, record twenty findings, fix ten, and re-scan.

**Maps to:** LPIC-1 110.1, 110.2; Linux+ Security ("OS hardening," "Account security"); LE 011.4.

---

### Chapter 61: Pluggable Authentication Modules (PAM) and Account Security

**What you get:** the ability to change how Linux checks a login without locking everyone out.

- 61.1 What PAM does: stacks of small modules, control flags, and the four management groups (authentication, account, password and session).
- 61.2 Configuration under `/etc/pam.d/` and `pam.conf`.
- 61.3 Key modules: `pam_unix`, password-quality checks, `pam_limits`, `pam_listfile`, `pam_sss`.
- 61.4 Name service switching and how it joins PAM when users come from LDAP (Chapter 52).
- 61.5 Lockout after failures, password history, and multi-factor logins.
- 61.6 Safe editing: always keep a root session open and test from a second one.

**Lab:** Enforce a password-quality rule and a three-failure lockout, then test both from a second session.

**Maps to:** LPIC-2 210.2; Linux+ Security ("Auth & accounting," "Account security").

---

### Chapter 62: Cryptography in Practice: GnuPG, OpenSSL, and Disk Encryption

**What you get:** the ability to protect files, mail, keys and disks, and to check that what you downloaded is what the author published.

- 62.1 Concepts: hashing, symmetric and asymmetric encryption, digital signatures, certificates and key management.
- 62.2 GnuPG: configuration, key creation, encrypting, decrypting, signing, verifying and revoking; `gpg-agent` and the `~/.gnupg` directory.
- 62.3 SSH keys and host keys (Chapter 46) as everyday public-key cryptography.
- 62.4 OpenSSL: keys, certificate requests and certificates (Chapter 49); the OpenSSL 4 series that current distributions and the latest Linux From Scratch book now carry.
- 62.5 Disk and file encryption with dm-crypt and LUKS.
- 62.6 Post-quantum cryptography in outline: newer enterprise releases (such as RHEL 10.3) now list post-quantum support among their features.
- 62.7 Verifying downloads with signatures and checksums.

**Lab:** Encrypt a data partition with LUKS, mount it at boot with a key file, and verify that a stolen disk image is unreadable.

**Maps to:** LPIC-1 110.3; LPIC-2 203.3 (dm-crypt and LUKS), 208.2; Linux+ Security ("Cryptography").

---

### Chapter 63: SELinux and Other Linux Security Modules

**What you get:** the ability to leave SELinux switched on and still get work done, by reading denials instead of disabling the thing.

- 63.1 Discretionary versus mandatory access control, and why a second set of rules exists.
- 63.2 SELinux modes: enforcing, permissive and disabled; setting them temporarily and permanently.
- 63.3 Contexts: listing the SELinux context of files and processes, and restoring default file contexts.
- 63.4 Port labels: letting a service listen on a non-standard port.
- 63.5 Booleans: switching policy features on and off.
- 63.6 Reading and fixing denials from the audit log.
- 63.7 Creating and enforcing mandatory access control with SELinux.
- 63.8 The Linux Security Module framework and AppArmor as the other major implementation, including its newer ability to load compressed policies (Linux 7.3).
- 63.9 SELinux and containers (Chapter 66).

**Lab:** Move a web server's content to a custom directory and port, hit the denials, and fix them with labels and a boolean rather than by disabling SELinux.

**Maps to:** RHCSA "Manage security" (set enforcing and permissive modes; list SELinux file and process context; restore default file contexts; manage port labels; use boolean settings); LFCS "Create and enforce MAC using SELinux"; Linux+ Troubleshooting (SELinux issues).

---

### Chapter 64: Auditing, Scanning, Intrusion Detection, and Compliance

**What you get:** a view from the attacker's side and a record that proves what happened.

- 64.1 The audit system: enabling auditing, watching files and system calls, and searching the results.
- 64.2 Scanning your own hosts: ports with `nmap`, awareness of vulnerability scanners such as OpenVAS.
- 64.3 Intrusion detection: awareness of Snort; `fail2ban` for banning abusive sources; host-level integrity tools; verifying file integrity.
- 64.4 Where security alerts come from: vendor advisories, CERT organizations and mailing lists.
- 64.5 Patching and vulnerability management in practice.
- 64.6 Running compliance scans and maintaining a standard.
- 64.7 First moves in an incident: preserve evidence before you clean up.

**Lab:** Ban a brute-force attacker automatically, then reconstruct their attempts from the audit and journal logs.

**Maps to:** LPIC-2 212.4; Linux+ Security ("Compliance").

---