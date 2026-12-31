# R2｜第二次測試（2026-12-31）

> 負責 R2 主機工程師．第一次測試的文件在[上一層](../README.md)

## 和第一次相比的改進

第一次測試是 2026-12-24，以下改進在 2026-12-24 到 12-31 之間完成，日期寫在各列；沒寫日期的是 2026-12-29。

| 上次的問題 | 這次做了什麼 | 結果 | 佐證 |
|---|---|---|---|
| 主機被直接關機 5 次（含課堂示範 1 次），每次都要手動開機 | 開啟停止保護 | 主機不能被直接停止 | [主機狀態](evidence/R2v2-07-host.png) |
| 主機、硬碟、固定 IP 都是手動設定，沒有範本可以對照 | 三項都匯入 CloudFormation 堆疊 `r2-luanti-host` | 設定寫成範本，匯入時主機沒有重開 | [範本](../config/luanti-import.yaml)、[過程](CloudFormation-主機匯入.md) |
| 設定被改過，很難看出來 | 用偏移偵測比對範本和實際設定 | 三項都是 `IN_SYNC` | [偏移偵測](evidence/R2v2-13-eip-drift.png) |
| 更新設定時，可能誤換或誤刪主機 | 加上堆疊政策 | 不能透過堆疊更新換掉或刪除這三項 | [堆疊政策](evidence/R2v2-12-eip-stack-policy.png) |
| 改完設定，要確認玩家還連得上 | 兩次匯入後都進遊戲測試 | 15:27、16:02 都正常 | [第一次](evidence/R2v2-01-game-after-import.png)、[第二次](evidence/R2v2-15-game-after-eip.png) |
| 容器被停掉後不會自己啟動，12/24 手動處理花了 4 分鐘 | 主機每分鐘檢查一次，停了就自動啟動；存檔有缺或 R4 正在還原時不啟動 | 12/31 09:56 啟用，還沒有實際停容器測試 | [腳本](../config/luanti-autostart.sh) |
| 主機重開後要確認遊戲有沒有起來 | 加上開機腳本（User Data），每次開機檢查主機並啟動遊戲 | 12/24 16:52 主機重開後，16:53 確認容器已自動啟動 | [腳本](../config/user-data-boot.txt)、[說明](../T04-開機自動上線.md) |
| 記憶體只有約 913 MiB，沒有備用空間 | 加上 1 GB swap，並限制 Run Command 最多用半顆 vCPU | 12/24 16:00 確認生效 | [swap](evidence/R2v2-16-swap.jpg)、[CPU 上限](evidence/R2v2-17-cpu-limit.jpg)（12/31 查詢） |
| 主機可能被誤刪 | 開啟終止保護 | 12/29 15:52 確認生效 | [保護設定](evidence/R2v2-18-stop-termination-protection.jpg)（12/31 查詢） |

## 文件

| 文件 | 內容 |
|---|---|
| [`CloudFormation-主機匯入.md`](CloudFormation-主機匯入.md) | 主機、硬碟、固定 IP 匯入 CloudFormation 的步驟與結果 |
| [`R2-事故處理手冊.md`](R2-事故處理手冊.md) | 依看到的狀況查處理步驟，指令待實測 |
| [`../config/luanti-import.yaml`](../config/luanti-import.yaml) | CloudFormation 範本 |
| [`../config/user-data-boot.txt`](../config/user-data-boot.txt) | 開機腳本（User Data） |
| [`../config/luanti-autostart.sh`](../config/luanti-autostart.sh)、[`.service`](../config/luanti-autostart.service)、[`.timer`](../config/luanti-autostart.timer) | 每分鐘檢查容器，停了就啟動 |
| [`evidence/`](evidence/) | 截圖 `R2v2-01`～`R2v2-18` |

<!-- 24in -->
