# R2｜第二次測試（2026-12-31）

> 負責 R2 主機工程師．第一次測試的文件在[上一層](../README.md)

## 和第一次相比的改進

第一次測試是 2026-12-24，以下改進在 2026-12-29 完成。

| 上次的問題 | 這次做了什麼 | 結果 | 佐證 |
|---|---|---|---|
| 主機被直接關機 4 次，每次都要手動開機 | 開啟停止保護 | 主機不能被直接停止 | [主機狀態](evidence/R2v2-07-host.png) |
| 主機、硬碟、固定 IP 都是手動設定，沒有範本可以對照 | 三項都匯入 CloudFormation 堆疊 `r2-luanti-host` | 設定寫成範本，匯入時主機沒有重開 | [範本](../config/luanti-import.yaml)、[過程](CloudFormation-主機匯入.md) |
| 設定被改過，很難看出來 | 用偏移偵測比對範本和實際設定 | 三項都是 `IN_SYNC` | [偏移偵測](evidence/R2v2-13-eip-drift.png) |
| 更新設定時，可能誤換或誤刪主機 | 加上堆疊政策 | 不能透過堆疊更新換掉或刪除這三項 | [堆疊政策](evidence/R2v2-12-eip-stack-policy.png) |
| 改完設定，要確認玩家還連得上 | 兩次匯入後都進遊戲測試 | 15:27、16:02 都正常 | [第一次](evidence/R2v2-01-game-after-import.png)、[第二次](evidence/R2v2-15-game-after-eip.png) |

其他改進在測試後補上。

## 文件

| 文件 | 內容 |
|---|---|
| [`CloudFormation-主機匯入.md`](CloudFormation-主機匯入.md) | 主機、硬碟、固定 IP 匯入 CloudFormation 的步驟與結果 |
| [`R2-事故處理手冊.md`](R2-事故處理手冊.md) | 依看到的狀況查處理步驟，指令待實測 |
| [`../config/luanti-import.yaml`](../config/luanti-import.yaml) | CloudFormation 範本 |
| [`evidence/`](evidence/) | 截圖 `R2v2-01`～`R2v2-15` |

<!-- 24in -->
