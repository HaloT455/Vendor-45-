# NX03 vendor preservation contract
Keep the exact tested R42A / NX02 S8+ dream2lte vendor image:
474431488 bytes, SHA-256 29fe3a437f42dd430c3d722f6e97c717b4eb263782994e90ddbf558bb5ce09bc.
No modification or repack, including camera HAL, graphics, power HAL, blobs,
permissions or labels. This branch adds only the read-only NX03 test collector
and documentation; no claim of a vendor rebuild from source. CI publishes
the verified private original vendor alongside the new kernel-built boot.
Rollback to nexus-nx02-exact-50781840398. No flash commands.
