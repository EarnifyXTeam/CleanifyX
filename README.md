<div align="center">
  <img src="assets/cleanifyx_logo.png" alt="CleanifyX Logo" width="110" />
  <h1>CleanifyX</h1>
  <p><strong>Smart Windows Temp & Cache Cleaner</strong></p>
  <p>Developed by <strong>Suraj Kumar</strong> • <strong>EarnifyX Automation</strong></p>

  <p>
    <a href="https://t.me/EarnifyXAutomationIN">Telegram Channel</a> •
    <a href="https://whatsapp.com/channel/0029VbD422MGOj9lYSbcc72c">WhatsApp Channel</a>
  </p>
</div>

---

## Overview

**CleanifyX** is a modern, user-friendly Windows desktop utility built with Python and CustomTkinter to safely scan, preview, and clean temporary files, browser caches, graphics shader caches, error reports, and large forgotten files.

## Key Features

- **Simple Hero Dashboard (`Quick Clean`):** One-click **Scan PC Now** and **Clean Now** with live C: Drive health tracking.
- **4 Easy Cleanup Groups:**
  - **Junk & Temp Files** (`%TEMP%` & `C:\Windows\Temp`)
  - **Browser Cache** (Chrome, Edge, Brave — *passwords, cookies & history stay completely safe*)
  - **System & App Cache** (DirectX/NVIDIA/AMD Shader Cache, Crash Dumps, Thumbnails, Dev Caches & Custom Folders)
  - **Recycle Bin** (Optional toggle)
- **Large Files & Old Installers Finder:** Scan `Downloads`, `Desktop`, or any folder for huge files and old `.exe`/`.msi`/`.zip`/`.iso` installers, with safe **Move to Recycle Bin** support.
- **Smart Safety Guards:**
  - Preview-first workflow (nothing is deleted until confirmed).
  - Age filter (`Older than 24 hours` by default) to protect active installers.
  - Automatic skipping of locked/in-use files and symlink escapes.
  - Custom **Exclusions (Never Delete)** list & **Custom Cleanup Folders**.
- **Alerts & Reporting:** In-app toast alert banner with optional sound chimes, cleanup summary popup, lifetime space-freed stats, and `.txt` report export.
- **Quick Tools:** Built-in **Flush DNS Cache**, **Dark / Light Mode**, and one-click **Run as Admin**.

## Tech Stack

- **Python 3.10+**
- **CustomTkinter** (`>=6.0.0`)
- **Pillow** (`>=10.0.0`)

## Installation & Usage

```bash
pip install -r requirements.txt
python app.py
```

Or double-click `run_app.bat` on Windows.

## Running Tests

```bash
python -m unittest -v test_cleaner.py
```

---

<div align="center">
  © 2026 EarnifyX Automation • Developed by Suraj Kumar
</div>
