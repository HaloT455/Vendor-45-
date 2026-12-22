# ALICE NEXUS NX04 vendor preservation contract
S8+ dream2lte only. Retain the byte-identical NX03/NX02/NX01/R42A vendor:
474431488 bytes, SHA-256 29fe3a437f42dd430c3d722f6e97c717b4eb263782994e90ddbf558bb5ce09bc.
The branch changes the diagnostic collector and this contract only.
No camera HAL, GPU, power HAL, thermal, firmware, SELinux, labels or permissions
changes; no repack from an unverified older vendor source.
CI publishes the validated private original vendor beside the rebuilt NX04 boot.
Device behavior is unproven; compare with NX03, keep its rollback pair.
