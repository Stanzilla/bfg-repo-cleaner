BFG Repo-Cleaner 
================

_Removes large or troublesome blobs like git-filter-branch does, but faster - and written in [Blood](https://github.com/anomalyco/blood)_ - [Fund the BFG](https://j.mp/fund-bfg)

```
$ bfg --strip-blobs-bigger-than 1M --replace-text banned.txt repo.git
```

The BFG is a simpler, faster ([10 - 720x](https://docs.google.com/spreadsheet/ccc?key=0AsR1d5Zpes8HdER3VGU1a3dOcmVHMmtzT2dsS2xNenc) faster)
alternative to `git-filter-branch` for cleansing bad data out of your Git repository:

* Removing **Crazy Big Files**
* Removing **Passwords, Credentials** & other **Private data**

Download
--------

The [releases](https://github.com/Stanzilla/bfg-repo-cleaner/releases) have a program for Linux (x86-64, glibc 2.34 or newer), macOS (ARM64) and Windows (x86-64). To make sure that a file comes from this repository, use the [GitHub CLI](https://cli.github.com):

```
gh attestation verify bfg-linux-x86_64.tar.gz -R Stanzilla/bfg-repo-cleaner
```

The programs have no Apple or Microsoft signature. If macOS blocks the program, run `xattr -d com.apple.quarantine bfg`. If Windows shows a warning, select "More info" and then "Run anyway".

The source, the build steps and the checks are in [`bfg-blood`](bfg-blood/README.md).

Main documentation for The BFG is here : **https://rtyley.github.io/bfg-repo-cleaner/**
