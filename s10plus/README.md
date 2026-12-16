# ALice S10+ vendor reconstruction (starter)
SM-G975F / beyond2lte / Exynos9820; vendor SDK 31, G975FXXSGHWC1.
Input is a TWRP-style TAR named vendor.erofs.win, not a raw EROFS image.
Observed TAR SHA256: ae73cec04470a755c6cb4fb0861ad6b84424bc362aa09de0fc6377e8a39c1ef6.
1820 entries: 1538 regular files, 188 symlinks, 94 directories. SELinux labels are recorded as RHT.security.selinux.
Reference source: https://github.com/LineageOS/android_device_samsung_exynos9820-common/tree/lineage-19.1
Reference proprietary blobs: https://github.com/TheMuppets/proprietary_vendor_samsung_beyond2lte
Use the supplied backup as canonical binary payload, not substitute AOSP HAL blobs.
The vendor fstab declares ext4; verify the active boot ramdisk mount type and partition capacity before creating an EROFS test image.
This branch is a starter only: the backup payload and pinned per-file manifest have not been uploaded, no image has been built or booted. Root directory metadata and original EROFS superblock/AVB footer are not available in the TAR.
Keep S8+ files untouched. Import into this directory using the companion local starter package.
