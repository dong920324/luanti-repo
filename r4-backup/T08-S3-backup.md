# T08 — S3 世界備份與 Versioning

## Solution
私有 S3 備份 bucket 啟用 Versioning。主機以 systemd service/timer 每 5 分鐘將世界資料備份至 backups/。對 SQLite 資料庫分別做 online backup，將必要檔案另複製至暫存目錄，打包成 UTC 時間命名的 tar.gz，再使用 EC2 Role 上傳。

備份清單：auth.sqlite、map.sqlite、mod_storage.sqlite、players.sqlite、env_meta.txt、force_loaded.txt、ipban.txt、map_meta.txt、world.mt。

## 實作驗證

~~~bash
sudo systemctl status luanti-r4-backup.timer --no-pager
sudo systemctl list-timers --all luanti-r4-backup.timer
sudo journalctl -u luanti-r4-backup.service -n 25 --no-pager
~~~

- 維護前手動備份成功，S3 顯示 15:37（台北）備份物件。
- R2 重啟服務後恢復 timer；15:57、16:00 成功上傳，日誌有 SUCCESS。
- 測試物件多版本與 delete marker 復原已確認，不等於正式世界復原。
- 實機 systemctl cat 已確認 [service](config/luanti-r4-backup.service) 與 [timer](config/luanti-r4-backup.timer)；依畫面完整轉錄，已取得 /usr/local/sbin/luanti-r4-world-backup.sh 的實機 cat 完整輸出，交件版 [備份腳本](config/luanti-r4-world-backup.sh) 僅將私人 S3 bucket 名稱改為占位符；其餘邏輯保留。

| 實際設定 | 用途 |
|---|---|
| Type=oneshot / User=root | 每次啟動執行一輪備份，使用 root 執行身分 |
| Wants / After=network-online.target | 網路啟動順序 |
| OnCalendar=*-*-* *:00/5:00 | 每五分鐘的日曆排程 |
| AccuracySec=1s | 排程觸發精度設定 |
| Persistent=false | 不補跑關閉期間錯過的日曆排程 |
| TimeoutStartSec=5min | 備份啟動作業逾時上限 |
| Nice=10 | 降低備份程序的 CPU 排程優先程度 |

2026-12-22 完整 unit 畫面已核對並加入證據。

![私有 bucket 與 Versioning 設定](evidence/T08-03-bucket-block-public-access-redacted.png)

![測試物件的 delete marker](evidence/T08-17-delete-marker-visible-redacted.png)

![測試物件版本復原](evidence/T08-09-recovered-versions-redacted.png)

![排程設定](evidence/T08-25-systemd-timer-config.png)

![實機完整 service 與 timer](evidence/T08-30-systemd-service-and-timer.png)

![維護前 S3 備份物件](evidence/T10-37-s3-backup-before-restart-redacted.png)

![重啟後排程恢復與上傳成功](evidence/T10-39-backup-timer-resumed-success-redacted.png)

## 實際備份腳本設計

| 階段 | 方法與目的 |
|---|---|
| 初始化 | set -euo pipefail，umask 077；使用 mktemp 建立私人暫存目錄，UTC 時間命名 |
| 前置檢查 | 確認 world 目錄、world.mt、map.sqlite 存在；STS ARN 檢查 luanti-ec2-role 身分 |
| 資料備份 | 遞迴複製世界目錄，拒絕 symlink 與非一般檔案；SQLite 使用唯讀連線與 backup API，跳過 WAL/SHM/journal sidecar |
| 資料檢查 | 每份 SQLite 備份執行 PRAGMA quick_check，任何異常即停止；Python 階段 timeout 120s |
| 封存 | tar.gz 壓縮，tar -tzf 驗證封存檔可讀 |
| 上傳 | AWS CLI aws s3 cp 至私人 bucket backups/，只在上傳成功後印出 SUCCESS |
| 清理 | EXIT trap 清理本次 mktemp 暫存目錄 |

2026-12-22 於原 EC2 主機使用 bash -n 語法檢查，輸出 [OK] Backup script syntax verified；檢查不執行腳本。本機 Git Bash 啟動受限，未另行執行腳本；成功證據來自原實機排程日誌。封存可讀與 SQLite quick_check 不等於完整復原驗收。上傳後沒有另行下載比對 SHA-256；常態備份角色的權限不包含讀取備份物件。

![實機備份腳本語法檢查成功](evidence/T08-31-backup-script-syntax-verified.png)

~~~bash
sudo bash -n /usr/local/sbin/luanti-r4-world-backup.sh \
  && echo "[OK] Backup script syntax verified"
~~~

## 限制
多 SQLite 檔案個別一致不等於跨資料庫同一時刻；應以 E5 實際復原驗證。備份檔和資料庫不得提交公開 GitHub。
