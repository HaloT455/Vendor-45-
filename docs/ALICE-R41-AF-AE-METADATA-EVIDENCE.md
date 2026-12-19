# ALICE V8 R41 — camera AF/AE evidence, 2026-12-20

Target: Galaxy S8+ dream2lte, Exynos8895, Vendor-45. Never use the old Test7 image as R41.

## Pinned working input

- bootold.img: e4231a9e5e76a05477ef9b316a2d2086f366b2b81fb06bd6d97383dff477303f
- vendor.img: 82000109ffc275bea1ee1479b086948c3cd4e1b32bf8831e352772d50df38cee
- Active 32-bit libexynoscamera3.so: 54a410bfbf94455668fbd5a8f286ad08d330a5555ae676f35d8b903f8132966b
- Private CI original verification and ELF route completed: runs 50522127875, 50524132654, 50555336720.

## Confirmed static findings

1. R3.1 DEX evidence: request 5102 waits for AF/AE callbacks; the app's fallback is 5000 ms. Photo callback path chooses partial OR total. checkAfInfo rejects null mode, state, or trigger. Do not disable autofocus, exposure, focus priority, flash or the timeout.
2. Native partial result copy preserves offset 0x29f4. Relative to DM start 0x2778 this is 0x27c. The dream2lte kernel fimc-is-metadata.h layout compiled on host yields DM size 0x1820, UDM size 0x3460 and request.pipelineDepth offset 0x27c (AF state 0xc0, trigger 0xbc, AF mode 0xa4, AE state 0xa0). This corroborates pipelineDepth, **not AF**. Do not edit that byte. Matching DM-relative offsets do not assert the complete kernel/userspace shot layout is identical.
3. ELF32 function translatePartialMetaData at 0x8b63c explicitly writes mode and state tags:
   - AF_MODE 0x10007 from shot 0x281c (0x8b704–0x8b720).
   - AF_STATE 0x1001e from shot 0x2838 (0x8b81c–0x8b83c).
   - AE_MODE/STATE, AWB_MODE/STATE also written.
   - AF_TRIGGER 0x10009 is not explicitly written in this function; need check initial metadata copy, request getter/filter and vendor extension.
   - translateControlMetaData at 0x89a38 does write 0x10009 from shot 0x2834 (0x89e02–0x89e18).
4. m_send3AAMeta constructs partial_result=1 (0x99e6e–0x99e78), m_sendMeta uses partial_result=2 (0x99cf4–0x99d00). Need inspect exact get-result vtable path to establish key placement.
5. The reported R37 frame 65 focus lock vs trigger frame 66 is not proof of a successful post-trigger lock. Preserve all real sensor states and frame association.

Status: static evidence, no patch yet and no boot/vendor export labeled fixed. Source evidence is retained privately. Do not claim successful device runtime test. No change to kernel, OC, thermal, root, graphics, radio, SELinux or other hardware. 
