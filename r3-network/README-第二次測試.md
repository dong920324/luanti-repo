# R3 網路工程師｜第二次測試（12/31）自動化

老師這次的三個要求，R3 對應如下：

| 老師要求 | R3 做了什麼 | 檔案 |
|---|---|---|
| GitHub Issue 溝通 | 開 Issue 列出待辦和需要誰配合 | `ISSUE-R3-自動化.md` |
| CloudFormation | 安全群組、Flow Logs、EventBridge 告警寫成範本 | `config/r3-network.yaml` |
| AWS Config | 檢查只開遊戲埠、不開 SSH | `config/r3-config-rules.yaml` |
| 指令化 | E3、E6、部署、漂移偵測都變成一行指令 | `scripts/r3-commands.sh` |

## 範本裡有什麼（r3-network.yaml）

| 資源 | 用途 | 對應任務 |
|---|---|---|
| `GameSecurityGroup` | 傳入 UDP 30000；傳出 UDP 30000、HTTPS 443；不開 SSH | T06 |
| `FlowLogGroup` + `FlowLogRole` + `VpcFlowLog` | 記錄所有連線，保留 7 天 | T20 |
| `SgRevokeFastAlert` | 遊戲埠規則被刪除或修改：寄一行摘要（不含帳號 ID、金鑰 ID、來源 IP），並叫 Lambda 修復 | E3 改善 |
| `SgAuthorizeCheck` | 有人新增規則：叫 Lambda 檢查，有多餘規則才通知（不自動刪） | E3 改善 |
| `AutoRestoreFunction` + `AutoRestoreRole` | 規則被刪時，Lambda 自動把 UDP 30000 加回去；權限只能「加規則」到遊戲安全群組 | E3 自動修復 |

**為什麼 NACL 沒有寫進範本：** 預設 VPC 的 NACL 是 AWS 自動建的，CloudFormation 不能接管。而且封鎖哪個 IP 要看當下的攻擊，所以改用指令 `block_ip` 處理（T21、E6）。

## 部署步驟（在 CloudShell）

```bash
cd scripts
bash r3-commands.sh lint                              # 1. 檢查範本
bash r3-commands.sh plan <VPC ID> <SNS 主題 ARN>      # 2. 建立變更集並預覽
bash r3-commands.sh apply <變更集名稱>                # 3. 確認後執行（要輸入 yes）
bash r3-commands.sh drift                             # 4. 漂移偵測
```

**注意：** 如果舊的 `luanti-vpc-flowlogs` 日誌群組還在，範本會建立失敗（名稱重複）。重建前先刪掉舊的，或部署時把 `FlowLogGroupName` 改成別的名稱。

## 比賽時的指令

| 情況 | 指令 |
|---|---|
| 收到 E3 告警 | `bash r3-commands.sh check` → 壞了就 `restore` |
| 被連續攻擊 | 範本的 Lambda 會自動加回；備用：`bash r3-commands.sh watch_sg` |
| 看 Lambda 有沒有修 | CloudWatch Logs → `/aws/lambda/luanti-game-sg-auto-restore`，找 `RESTORED` |
| 查是誰刪的 | `bash r3-commands.sh who` |
| E6 鬧場 | `bash r3-commands.sh find_ip 15`（查 `luanti-vpc-flowlogs-v2`）→ `block_ip 50 x.x.x.x/32` |
| 擋錯了 | `bash r3-commands.sh unblock 50` |

`block_ip` 執行時會問「自己人的 IP 開頭」，符合的就拒絕封鎖。IP 開頭不寫進 repo（repo 是公開的），也可以先 `export SAFE_PREFIX=...`。

`check`、`restore`、`find_ip` 會自動從 `r3-network` 堆疊的 Outputs 讀安全群組 ID 和 Flow Logs 日誌群組（`luanti-vpc-flowlogs-v2`），不用手動指定。

## AWS Config 規則（r3-config-rules.yaml）

| 規則 | 檢查什麼 | AWS 受管規則 |
|---|---|---|
| `luanti-game-sg-only-game-port` | 對全世界開放的只能是 UDP 30000 | `VPC_SG_OPEN_ONLY_TO_AUTHORIZED_PORTS` |
| `luanti-game-sg-no-ssh` | 不准開 SSH 22 | `INCOMING_SSH_DISABLED` |

部署前要先開 AWS Config 記錄器（全帳號一次就好，記錄範圍選「安全群組」可以省錢）。

## 驗證結果（12/29 實測）

| # | 測試 | 結果 | 截圖 |
|---|---|---|---|
| 1 | cfn-lint 檢查範本 | ✅ 零輸出 | `evidence/R3v2-01` |
| 2 | 變更集預覽 | ✅ 9 筆 Add，沒有取代 | `evidence/R3v2-02` |
| 3 | 部署堆疊 `r3-network` | ✅ CREATE_COMPLETE，4 筆 Outputs | `evidence/R3v2-03` |
| 4 | 模擬 E3：刪除 UDP 30000 | ✅ 收到 EventBridge 告警信 | `evidence/R3v2-04` |
| 5 | Lambda 自動修復 | ✅ 規則自動加回（規則 ID 改變），日誌出現 `RESTORED` | `evidence/R3v2-05`、`R3v2-06` |
| 6 | 漂移偵測 | ✅ 自動加回後 `MODIFIED`（描述不同）→ 改回後 9 項全部 `IN_SYNC` | `evidence/R3v2-06`、`R3v2-07` |
| 7 | 主機換掛新安全群組（15:00） | ✅ 換前規則比對一致；R2 15:02 測遊戲連線正常 | `evidence/R3v2-08` |
| 8 | E6 NACL 封鎖與解除 | ✅ 測試 IP 封鎖成功；自己人 IP 拒絕封鎖；解除後回到原狀 | `evidence/R3v2-09` |
| 9 | AWS Config 規則（堆疊 `r3-config-rules`） | ✅ 兩條規則皆 COMPLIANT | `evidence/R3v2-10` |
| 10 | 變更集：加入「修改規則」偵測 | ✅ 2 Add、4 Modify，安全群組不在清單內；R1 同意後執行 | `evidence/R3v2-11` |
| 11 | 把 UDP 30000 改成 30001 | ✅ 6 秒後 Lambda 補回 UDP 30000，並通知多出的 30001 | `evidence/R3v2-12`、`R3v2-13` |
| 12 | 多開一條規則（TCP 8080，測試用 IP） | ✅ Lambda 只通知、不刪除；測試後手動移除 | `evidence/R3v2-14`、`R3v2-15` |
| 13 | 通知只送摘要（隱私修正） | ✅ 變更集 5 Modify，安全群組不在清單內；R1 同意後執行 | `evidence/R3v2-16`、`R3v2-17` |

**已知小問題：** Lambda 補回規則時會再觸發一次檢查，同一件事可能收到 2 封通知。不影響修復，之後再修。

**改善前後：** 第一次測試 E3 第一次修復花 5 分鐘、全靠人工；現在規則被刪或被改，Lambda 約 6 秒自動加回，不需要人動手。

## 哪些放進 CloudFormation、哪些沒有

| 任務 | 已加入的資源 |
|---|---|
| T06 安全群組 | 遊戲用安全群組（只開 UDP 30000） |
| T20 Flow Logs | Flow Log、日誌群組、權限角色 |
| E3 防火牆 | EventBridge 規則、Lambda 自動修復、權限 |
| AWS Config | 2 條 Config 規則（`r3-config-rules`） |

沒有加入的部分：
- **T21 NACL 封鎖規則：** 要封誰是比賽當下才知道，用 `block_ip`／`unblock` 指令處理。
- **E6 找 IP：** 事故時才執行的查詢，用 `find_ip` 指令。
- **NACL 本身：** 預設 VPC 的 NACL，範本只引用。
- **主機：** 由 R2 的堆疊 `r2-luanti-host` 管理。

E6 是否封鎖由人判斷：連線多的不一定是鬧場，自動封鎖可能誤封正常玩家。

**注意：** 主機的安全群組已寫進 R2 的範本 `r2-luanti-host`。R3 範本如果會重建 `GameSecurityGroup`，要先通知 R2。
