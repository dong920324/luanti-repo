## [R3] 網路自動化：E3 防火牆一鍵檢查與修復

### 負責人
- 負責：R3 網路工程師
- 驗收：R1
- 需要配合：R2（主機換掛安全群組）、R5（SNS 告警主題）、R6（CloudTrail 查證、AWS Config 記錄器）

### 問題（第一次測試的結果）
- E3 安全群組的 UDP 30000 被攻擊機刪了 7 次（14:10、14:20、16:40～16:50 共 5 次）
- 全靠人手動點主控台加回，第一次修復花了 5 分鐘
- 告警走 CloudTrail → CloudWatch Logs，最慢延遲約 6 分鐘才寄信
- 兩台攻擊機輪流刪，手動修不完

### 預計改善
| 項目 | 做法 | 檔案 |
|---|---|---|
| CloudFormation | 安全群組、Flow Logs、EventBridge 快速告警、Lambda 自動修復寫成範本 | `config/r3-network.yaml` |
| 指令自動化 | 檢查、加回、自動盯、查 IP、封鎖寫成腳本 | `scripts/r3-commands.sh` |
| 資源設定紀錄 | AWS Config 記錄安全群組變更，檢查只開遊戲埠、不開 SSH | `config/r3-config-rules.yaml` |

### 驗收條件（怎麼判斷改善有效）
| # | 測試 | 預期結果 |
|---|---|---|
| 1 | `bash r3-commands.sh lint` | cfn-lint 零輸出 |
| 2 | `bash r3-commands.sh plan ...` 建立變更集 | 沒有 `Replacement=True` |
| 3 | 部署後 `bash r3-commands.sh check` | 顯示「OK：UDP 30000 0.0.0.0/0 還在」 |
| 4 | 手動刪除 UDP 30000 | 1 分鐘內收到 EventBridge 告警信 |
| 5 | 手動刪除 UDP 30000，不做任何事 | Lambda 數秒內自動加回，日誌出現 `RESTORED` |
| 6 | `bash r3-commands.sh drift` | 刪除後顯示 `DRIFTED`，加回後顯示 `IN_SYNC` |
| 7 | AWS Config 資源時間軸 | 看得到刪除前後的安全群組規則差異 |
| 8 | AWS Config 規則 | 兩條規則都是「合規」 |

### 執行紀錄（做完再填）
| # | 執行指令 | 實際輸出 | 結果 | 截圖 |
|---|---|---|---|---|
| 1 | `bash r3-commands.sh lint` | cfn-lint 通過（沒有輸出 = 沒有錯） | ✅ | R3v2-01 |
| 2 | `bash r3-commands.sh plan vpc-068f… <SNS ARN>` | 9 筆 Add，Replacement 全部 None | ✅ | R3v2-02 |
| 3 | `bash r3-commands.sh check` | OK：UDP 30000 0.0.0.0/0 還在 | ✅ | R3v2-04 |
| 4 | `aws ec2 revoke-security-group-ingress …`（模擬 E3） | 收到 EventBridge 告警信 | ✅ | 告警信 |
| 5 | 同上，不做任何事 | 規則 ID 由 sgr-097e… 變 sgr-0994…，Lambda 日誌出現 `RESTORED udp 30000` | ✅ | R3v2-05、R3v2-06 |
| 6 | `bash r3-commands.sh drift` | 自動加回後 GameSecurityGroup `MODIFIED`（描述不同）→ 改回描述後 9 項全部 `IN_SYNC` | ✅ | R3v2-06、R3v2-07 |
| 7 | AWS Config 資源時間軸 | R6 15:11 開記錄器，之後尚無安全群組變更；12/30 演練時驗證 | ⏳ | |
| 8 | 部署堆疊 `r3-config-rules`，查合規狀態 | 2 筆 Add；`luanti-game-sg-only-game-port`、`luanti-game-sg-no-ssh` 皆 `COMPLIANT` | ✅ | R3v2-10 |
| 9 | `block_ip 50 203.0.113.5/32` → `block_ip 51 <自己人的 IP>` → `unblock 50` | 測試 IP 封鎖成功；自己人 IP 拒絕封鎖；解除後 NACL 回到原狀 | ✅ | R3v2-09 |
| 10 | 15:00 把 luanti-server 換成新安全群組 | 換前規則比對一致；R2 15:02 測遊戲連線正常 | ✅ | R3v2-08 |
| 11 | 變更集 `r3-20261229-073956`：加入「修改規則」偵測 | 2 Add、4 Modify，安全群組不在清單內；R1 15:50 同意，16:05 執行 | ✅ | R3v2-11 |
| 12 | 把 UDP 30000 改成 30001（`modify-security-group-rules`） | 16:10:44 改 → 16:10:50 Lambda 補回 UDP 30000（6 秒），並通知多出的 30001 | ✅ | R3v2-12、R3v2-13 |
| 13 | 多開 TCP 8080（只給測試用 IP 203.0.113.5） | Lambda 只通知、不刪除；測試後手動移除，最後只剩 UDP 30000 | ✅ | R3v2-14、R3v2-15 |
| 14 | 變更集 `r3-20261229-081850`：通知只送摘要 | 5 Modify，安全群組不在清單內；R1 16:26 同意後執行，通知不再含帳號 ID | ✅ | R3v2-16、R3v2-17 |

已知小問題：Lambda 補回規則時會再觸發一次檢查，同一件事可能收到 2 封通知。不影響修復，之後再修。

測試失敗時，在這裡補上：失敗原因、修正方式、複測結果。

### 費用（估計）
- CloudFormation、EventBridge、cfn-lint：免費
- Lambda：每月前 100 萬次免費，這個用量是 0 元
- VPC Flow Logs：照日誌量收費，保留 7 天，量很小
- AWS Config：照記錄和檢查次數收費，只記錄安全群組，每月約 US$1 以內

### 交接（若仍有問題才填）
- 已嘗試的做法：
- 待確認事項：
- 下一位接手：
