#!/usr/bin/env bash
# Run on the owner's Zorin machine, with the original ZIP available locally.
# Creates a private input/CI repository; does not upload to public Vendor-45.
set -euo pipefail
ZIP=${1:-"$HOME/Downloads/ALICE-R41-ORIGINAL.zip"}
REPO="HaloT455/ALICE-R41-private-ci"
SOURCE="HaloT455/Vendor-45-"
REF="8a9f6fee18b970a3c572e183e27768e803db2307"
for c in gh python3 base64; do
    command -v "$c" >/dev/null || { echo "Missing $c. Install it first."; exit 1; }
done
test -f "$ZIP"
test "$(basename "$ZIP")" = ALICE-R41-ORIGINAL.zip
python3 - "$ZIP" <<'PY'
import sys, zipfile, hashlib
expected = {
 'bootold.img': (39067648, 'e4231a9e5e76a05477ef9b316a2d2086f366b2b81fb06bd6d97383dff477303f'),
 'vendor.img': (474431488, '82000109ffc275bea1ee1479b086948c3cd4e1b32bf8831e352772d50df38cee')
}
with zipfile.ZipFile(sys.argv[1]) as z:
    entries = z.infolist()
    if len(entries) != len(expected) or {e.filename for e in entries} != set(expected):
        raise SystemExit('Wrong ZIP names')
    for e in entries:
        size, sha = expected[e.filename]
        if e.file_size != size:
            raise SystemExit('Wrong size: ' + e.filename)
        with z.open(e) as f:
            d = hashlib.file_digest(f, 'sha256').hexdigest()
        if d != sha:
            raise SystemExit('Wrong SHA256: ' + e.filename)
        print(e.filename, 'OK', d)
PY
gh auth status --hostname github.com
test "$(gh api user --jq .login)" = "HaloT455" || { echo "Sign in as HaloT455 first."; exit 1; }
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
gh api "repos/$SOURCE/contents/ci/alice-r41-private-audit.yml?ref=$REF" --jq .content | base64 -d > "$tmp/workflow.yml"
test -s "$tmp/workflow.yml"
if ! gh repo view "$REPO" --json nameWithOwner >/dev/null 2>&1; then
    gh repo create "$REPO" --private --add-readme --description "Private ALICE R41 original image CI"
fi
test "$(gh repo view "$REPO" --json isPrivate --jq .isPrivate)" = true || { echo "Refusing PUBLIC repository"; exit 1; }
path=".github/workflows/alice-r41-private-audit.yml"
if gh api "repos/$REPO/contents/$path" --jq .content > "$tmp/existing.b64" 2>/dev/null; then
    base64 -d "$tmp/existing.b64" > "$tmp/existing.yml"
    cmp "$tmp/workflow.yml" "$tmp/existing.yml" || { echo "Existing workflow differs. No overwrite."; exit 1; }
else
    gh api --method PUT "repos/$REPO/contents/$path" \
      -f message="Install pinned private R41 audit workflow" \
      -f content="$(base64 -w0 "$tmp/workflow.yml")" --jq .commit.sha
fi
if gh release view r41-original --repo "$REPO" >/dev/null 2>&1; then
    echo "Release already exists; no asset overwritten. Verify it in the private repo."
    exit 1
fi
gh release create r41-original "$ZIP" --repo "$REPO" --draft --title "R41 original pair (private)" --notes "Exact boot-tested original input for read-only camera audit."
gh release edit r41-original --repo "$REPO" --draft=false
echo "Private CI: https://github.com/$REPO/actions"
echo "The first job extracts the real images. It does not output a camera-fixed image."
