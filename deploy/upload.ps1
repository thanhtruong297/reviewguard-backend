# ============================================================
# upload.ps1 -- Upload ReviewGuard backend len VPS
# Chay tren Windows PowerShell:
#   cd "D:\DU AN MAR\backend\deploy"
#   .\upload.ps1
#
# Yeu cau: OpenSSH client (co san tren Windows 10+)
# ============================================================

$VPS_HOST = "38.247.143.251"
$VPS_PORT = "10022"
$VPS_USER = "Admin"
$VPS_TARGET = "/opt/reviewguard/backend"
$LOCAL_BACKEND = "D:\DU AN MAR\backend"

Write-Host "=== ReviewGuard Backend Deploy ===" -ForegroundColor Cyan
Write-Host "Target: $VPS_USER@${VPS_HOST}:${VPS_PORT}" -ForegroundColor Yellow

# --- Buoc 1: Tao thu muc tren VPS neu chua co ---
Write-Host "`n[1/4] Tao thu muc tren VPS..." -ForegroundColor Green
ssh -p $VPS_PORT "${VPS_USER}@${VPS_HOST}" "sudo mkdir -p $VPS_TARGET && sudo chown -R Admin:Admin $VPS_TARGET"

# --- Buoc 2: Tao file danh sach loai tru (.env, firebase key) ---
Write-Host "`n[2/4] Chuan bi danh sach loai tru..." -ForegroundColor Green
$EXCLUDE_FILE = "$env:TEMP\rsync_exclude.txt"
@(
    ".env",
    "firebase-service-account.json",
    "__pycache__/",
    "*.pyc",
    "*.pyo",
    ".pytest_cache/",
    "*.egg-info/",
    "dist/",
    "build/",
    ".venv/",
    "venv/",
    "deploy/"
) | Set-Content -Path $EXCLUDE_FILE -Encoding utf8

Write-Host "  File loai tru: .env, firebase-service-account.json, __pycache__, .venv" -ForegroundColor DarkYellow

# --- Buoc 3: Upload bang scp (tru cac file nhay cam) ---
Write-Host "`n[3/4] Upload files len VPS (scp)..." -ForegroundColor Green
Write-Host "  CANH BAO: .env va firebase-service-account.json se KHONG duoc upload." -ForegroundColor Red
Write-Host "  Hay them 2 files nay thu cong qua sftp sau khi deploy." -ForegroundColor Red

# Tao danh sach files can upload (loai tru file nhay cam)
$filesToUpload = Get-ChildItem -Path $LOCAL_BACKEND -Recurse -File | Where-Object {
    $_.Name -ne ".env" -and
    $_.Name -ne "firebase-service-account.json" -and
    $_.FullName -notmatch "\\__pycache__\\" -and
    $_.FullName -notmatch "\\.venv\\" -and
    $_.FullName -notmatch "\\venv\\" -and
    $_.FullName -notmatch "\\deploy\\" -and
    $_.Extension -notin @(".pyc", ".pyo")
}

Write-Host "  So files se upload: $($filesToUpload.Count)" -ForegroundColor Cyan

# Upload tung file, giu nguyen cau truc thu muc
$uploadErrors = 0
foreach ($file in $filesToUpload) {
    # Tinh duong dan tuong doi so voi $LOCAL_BACKEND
    $relativePath = $file.FullName.Substring($LOCAL_BACKEND.Length).TrimStart("\").Replace("\", "/")
    $remoteDir = "$VPS_TARGET/" + ($relativePath | Split-Path -Parent).Replace("\", "/")
    $remoteDir = $remoteDir -replace "/+", "/"

    # Tao thu muc tren VPS
    ssh -p $VPS_PORT "${VPS_USER}@${VPS_HOST}" "mkdir -p `"$remoteDir`"" 2>$null

    # Upload file
    $remotePath = "$VPS_TARGET/$relativePath"
    $result = scp -P $VPS_PORT "`"$($file.FullName)`"" "${VPS_USER}@${VPS_HOST}:`"$remotePath`"" 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Host "  WARN: Khong upload duoc $relativePath" -ForegroundColor DarkYellow
        $uploadErrors++
    }
}

if ($uploadErrors -gt 0) {
    Write-Host "`n  $uploadErrors file khong upload duoc." -ForegroundColor Yellow
} else {
    Write-Host "  Upload hoan tat!" -ForegroundColor Green
}

# --- Buoc 4: Fix quyen tren VPS sau khi upload ---
Write-Host "`n[4/4] Fix quyen thu muc tren VPS..." -ForegroundColor Green
ssh -p $VPS_PORT "${VPS_USER}@${VPS_HOST}" "sudo chown -R www-data:www-data $VPS_TARGET && sudo chmod -R 755 $VPS_TARGET"

# Xoa file tam
Remove-Item -Path $EXCLUDE_FILE -Force -ErrorAction SilentlyContinue

Write-Host "`n============================================================" -ForegroundColor Cyan
Write-Host "Upload hoan tat!" -ForegroundColor Green
Write-Host ""
Write-Host "BUOC TIEP THEO (thu cong):" -ForegroundColor Yellow
Write-Host "  1. Upload .env qua sftp:" -ForegroundColor White
Write-Host "     sftp -P 10022 Admin@38.247.143.251" -ForegroundColor DarkCyan
Write-Host "     sftp> put `"D:\DU AN MAR\backend\.env`" /opt/reviewguard/backend/.env" -ForegroundColor DarkCyan
Write-Host ""
Write-Host "  2. Upload firebase-service-account.json qua sftp:" -ForegroundColor White
Write-Host "     sftp> put `"D:\DU AN MAR\backend\firebase-service-account.json`" /opt/reviewguard/backend/firebase-service-account.json" -ForegroundColor DarkCyan
Write-Host ""
Write-Host "  3. SSH vao VPS va chay setup:" -ForegroundColor White
Write-Host "     ssh -p 10022 Admin@38.247.143.251" -ForegroundColor DarkCyan
Write-Host "     sudo bash /tmp/setup_vps.sh          # neu chua setup" -ForegroundColor DarkCyan
Write-Host "     sudo systemctl restart reviewguard   # neu da setup" -ForegroundColor DarkCyan
Write-Host ""
Write-Host "  4. Kiem tra service:" -ForegroundColor White
Write-Host "     sudo systemctl status reviewguard" -ForegroundColor DarkCyan
Write-Host "     sudo journalctl -u reviewguard -f" -ForegroundColor DarkCyan
Write-Host "============================================================" -ForegroundColor Cyan
