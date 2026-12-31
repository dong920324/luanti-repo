# R2｜把現有主機納入 CloudFormation

> 負責 R2 主機工程師．區域 雪梨 `ap-southeast-2`．完成日期 2026-12-29．對應 Issue #21

## 做了什麼

用 CloudFormation 的**匯入（resource import）**，讓堆疊 `r2-luanti-host` 接管已經在運作的主機、硬碟和固定 IP。沒有建立新主機。分兩次匯入：先主機和硬碟，再固定 IP。

| 資源 | 處理方式 | 負責 |
|---|---|---|
| 主機 `luanti-server` | 已匯入，範本裡叫 `GameHost` | R2 |
| 硬碟 `luanti-server-ebs` | 已匯入，範本裡叫 `GameDisk` | R2 |
| 固定 IP `luanti-game-eip` | 已匯入，範本裡叫 `GameIp` | R2 |
| 安全群組 | 範本只引用 ID | R3 |
| IAM 角色、快照排程、兩個 S3 | 不在這份範本管理，角色只引用名稱 | R4 |

範本：[`config/luanti-import.yaml`](../config/luanti-import.yaml)。資源 ID 用參數帶入，參數檔不公開。

## 為什麼

- 最初的目標是用範本自動建立主機。
- 現階段沒有要換機器，所以改用匯入現有主機的方式，學習這個新模式。
- 匯入不會重建：主機、固定 IP、世界存檔都維持原樣。
- 之後改設定可以先看變更集，確認會動到什麼再執行。

## 過程（2026-12-29，台灣時間）

| 時間 | 事件 |
|---|---|
| 14:07 | 開啟主機的停止保護 |
| 14:39 | 和 R4 確認分工 |
| 15:00 | R3 更換主機的安全群組 |
| 15:02 | R2 進遊戲測試，連線正常 |
| 15:15 | 世界存檔備份，作為匯入前的備份 |
| 約 15:17 | 建立變更集 `import-2`，確認清單後刪掉舊的 `import-1` |
| 15:23 | R1 核對變更集 `import-2` 後同意執行 |
| 15:25:37 | 開始匯入 |
| 15:25:43 | 匯入完成，約 7 秒 |
| 約 15:26 | 設定堆疊政策，執行偏移偵測 |
| 15:27 | R2 進遊戲測試，連線正常 |
| 15:34 | R1 驗收 Issue #21 通過 |
| 15:40 | 建立固定 IP 的變更集 `import-3` |
| 15:50 | R1 核對 `import-3` 後同意 16:00 執行 |
| 16:00 | 世界存檔備份，作為匯入前的備份 |
| 16:01:06 | 開始匯入固定 IP |
| 16:01:10 | 匯入完成，約 4.5 秒 |
| 約 16:02 | 更新堆疊政策，執行偏移偵測 |
| 16:02 | R2 進遊戲測試，連線正常 |

匯入主機和硬碟前，範本通過 `cfn-lint` 檢查；另用 Codex 審查，範本不用改，操作說明改了 5 條。

## 怎麼做：主機和硬碟

以下是當時執行的指令。第 1、3、4 步會改到 AWS，已經執行過，不要重跑。區域 `ap-southeast-2` 已先設定好，所以指令沒有寫出來。

### 1. 建立變更集

只列出會動到什麼，還沒有匯入。

```bash
aws cloudformation create-change-set --stack-name r2-luanti-host \
  --change-set-name import-2 --change-set-type IMPORT \
  --template-body file://luanti-import-2.yaml --parameters file://params.json \
  --resources-to-import file://resources.json --output yaml
```

| 參數 | 用途 |
|---|---|
| `--template-body` | 範本，內容是 `config/luanti-import.yaml` 的主機和硬碟部分 |
| `--change-set-type IMPORT` | 指定這次是匯入，不是建立或更新 |
| `--parameters` | 範本各參數的值（不公開） |
| `--resources-to-import` | 指定要匯入哪一台主機、哪一顆硬碟（不公開） |

### 2. 核對變更集

```bash
aws cloudformation describe-change-set --stack-name r2-luanti-host --change-set-name import-2 \
  --query '[Status,ExecutionStatus,Changes[].ResourceChange.[Action,LogicalResourceId,PhysicalResourceId]]' \
  --output text
```

輸出（資源 ID 已遮）：

```text
CREATE_COMPLETE   AVAILABLE
Import            GameDisk         vol-****
Import            GameHost         i-****
```

### 3. 執行匯入

```bash
aws cloudformation execute-change-set --stack-name r2-luanti-host --change-set-name import-2
```

成功時沒有輸出。之後查詢堆疊狀態，看到 `IMPORT_COMPLETE` 就是完成。

### 4. 加上堆疊政策

第一段允許一般更新，第二段禁止透過堆疊更新換掉或刪除主機和硬碟。

```bash
aws cloudformation set-stack-policy --stack-name r2-luanti-host \
  --stack-policy-body '{"Statement":[
    {"Effect":"Allow","Principal":"*","Action":"Update:*","Resource":"*"},
    {"Effect":"Deny","Principal":"*","Action":["Update:Replace","Update:Delete"],"Resource":["LogicalResourceId/GameHost","LogicalResourceId/GameDisk"]}]}'
```

### 5. 偏移偵測

比對範本和主機的實際設定，不會改到主機。

```bash
ID=$(aws cloudformation detect-stack-drift --stack-name r2-luanti-host \
  --query StackDriftDetectionId --output text)
aws cloudformation describe-stack-drift-detection-status --stack-drift-detection-id "$ID" \
  --query '[DetectionStatus,StackDriftStatus]' --output text
```

第二條的 `--query` 是依當時的輸出補寫。輸出：

```text
DETECTION_COMPLETE  IN_SYNC
```

## 結果：主機和硬碟

| 檢查 | 結果 | 截圖 |
|---|---|---|
| 變更集 | ✅ 2 項匯入，刪除 0、取代 0 | [查看](evidence/R2v2-02-change-set.png) |
| 堆疊狀態與事件 | ✅ 匯入完成，約 7 秒 | [狀態](evidence/R2v2-03-stack-status.png)、[事件](evidence/R2v2-04-stack-events.png) |
| 刪除堆疊時的保護 | ✅ 主機和硬碟都設 `Retain`，會保留 | 見範本 |
| 堆疊政策 | ✅ 禁止換掉或刪除主機和硬碟 | [查看](evidence/R2v2-05-stack-policy.png) |
| 偏移偵測 | ✅ 兩個資源都是 `IN_SYNC` | [查看](evidence/R2v2-06-drift.png) |
| 主機狀態 | ✅ 匯入時沒有重開（啟動時間 13:35，早於匯入），停止保護已開啟 | [查看](evidence/R2v2-07-host.png) |
| 遊戲連線 | ✅ 15:27 正常，伺服器已連續運作 1 小時 51 分 | [查看](evidence/R2v2-01-game-after-import.png) |

截圖說明：

- 02～07 是把真實的指令和輸出排成終端畫面的圖，不是直接截視窗。
- 02 是執行前 15:25:25 的當時輸出；執行後 AWS 已查不到這個變更集。
- 03～07 是 15:28 用唯讀指令重查的結果。
- 圖中 AWS 回傳的時間是 UTC，台灣時間要加 8 小時。

## 怎麼做：固定 IP

固定 IP 加進同一個堆疊。以下第 1～3 步會改到 AWS，已經執行過，不要重跑。

### 1. 建立變更集

範本加上 `GameIp`，原有的五個參數沿用上次的值。`resources-eip.json` 指定要匯入哪一個固定 IP，不公開。

```bash
aws cloudformation create-change-set --stack-name r2-luanti-host \
  --change-set-name import-3 --change-set-type IMPORT \
  --template-body file://luanti-import-eip.yaml \
  --parameters ParameterKey=AmiId,UsePreviousValue=true ParameterKey=SubnetId,UsePreviousValue=true \
    ParameterKey=GameSecurityGroupId,UsePreviousValue=true ParameterKey=InstanceProfileName,UsePreviousValue=true \
    ParameterKey=DiskZone,UsePreviousValue=true \
  --resources-to-import file://resources-eip.json --output yaml
```

### 2. 執行匯入

```bash
aws cloudformation execute-change-set --stack-name r2-luanti-host --change-set-name import-3
```

### 3. 更新堆疊政策

禁止換掉或刪除的清單加入 `GameIp`。

```bash
aws cloudformation set-stack-policy --stack-name r2-luanti-host --stack-policy-body file://policy.json
```

`policy.json` 的內容：

```json
{
  "Statement": [
    {"Effect": "Allow", "Principal": "*", "Action": "Update:*", "Resource": "*"},
    {
      "Effect": "Deny",
      "Principal": "*",
      "Action": ["Update:Replace", "Update:Delete"],
      "Resource": [
        "LogicalResourceId/GameHost",
        "LogicalResourceId/GameDisk",
        "LogicalResourceId/GameIp"
      ]
    }
  ]
}
```

### 4. 偏移偵測

指令和主機、硬碟那次的第 5 步相同，結果是 `DETECTION_COMPLETE  IN_SYNC`。

## 結果：固定 IP

| 檢查 | 結果 | 截圖 |
|---|---|---|
| 匯入前的設定 | ✅ 已綁在主機上，不屬於任何堆疊 | [設定](evidence/R2v2-08-eip-before-import.png)、[堆疊](evidence/R2v2-09-eip-not-in-stack.png) |
| 變更集 | ✅ 1 項匯入，刪除 0、取代 0 | [查看](evidence/R2v2-10-eip-change-set.png) |
| 堆疊事件 | ✅ 匯入完成，約 4.5 秒 | [查看](evidence/R2v2-11-eip-stack-events.png) |
| 刪除堆疊時的保護 | ✅ 設 `Retain`，會保留 | 見範本 |
| 堆疊政策 | ✅ 主機、硬碟、固定 IP 都禁止換掉或刪除 | [查看](evidence/R2v2-12-eip-stack-policy.png) |
| 偏移偵測 | ✅ 三個資源都是 `IN_SYNC` | [查看](evidence/R2v2-13-eip-drift.png) |
| 綁定 | ✅ 仍綁在 `luanti-server`；16:01:06～16:01:34 查了 14 次，沒有重新綁定 | [查看](evidence/R2v2-14-eip-binding.png) |
| 遊戲連線 | ✅ 16:02 正常，伺服器已連續運作 2 小時 26 分，匯入時沒有重開 | [查看](evidence/R2v2-15-game-after-eip.png) |

截圖說明：

- 08～14 也是把真實的指令和輸出排成終端畫面的圖，不是直接截視窗。
- 08～10 是匯入前（15:39～15:40）查的，11～14 是匯入後（16:02）查的，每張圖上方有查詢時間。
- 圖中 AWS 回傳的時間是 UTC，台灣時間要加 8 小時。

## 之後怎麼改主機設定

1. 改 `config/luanti-import.yaml`，不要直接在主控台改。
2. 建立更新用的變更集，參數沿用原本的值（下列指令尚未實測）：

   ```bash
   aws cloudformation create-change-set --region ap-southeast-2 \
     --stack-name r2-luanti-host --change-set-name update-1 --change-set-type UPDATE \
     --template-body file://config/luanti-import.yaml \
     --parameters ParameterKey=AmiId,UsePreviousValue=true \
       ParameterKey=SubnetId,UsePreviousValue=true \
       ParameterKey=GameSecurityGroupId,UsePreviousValue=true \
       ParameterKey=InstanceProfileName,UsePreviousValue=true \
       ParameterKey=DiskZone,UsePreviousValue=true
   ```

3. 看變更集的「取代」（Replacement）欄。`True` 或 `Conditional` 都不要執行。
4. 確認沒問題再執行，完成後重做一次偏移偵測。

| 要改的項目 | 注意 |
|---|---|
| 主機規格 | 會停機，先在群組約時間 |
| 安全群組 | 由 R3 管理，更換後要一起更新參數 |
| 硬碟的 `Name` 標籤 | 不要改，R4 的快照用它找硬碟 |
| 固定 IP | 不要改綁定的主機，玩家用這個 IP 連線 |
| 映像檔、子網路 | 不要改，會變成換一台主機 |

## 範本沒有納入的設定

- **開機腳本（User Data）**：這次是匯入現有主機，寫進範本再更新會讓主機停機再開，所以沒有寫。內容另外放在 [`config/user-data-boot.txt`](../config/user-data-boot.txt)。
- **硬碟「終止時保留」**：維持現狀。主機有終止保護，存檔每 5 分鐘備份、硬碟每小時快照，在這個 lab 中不構成安全風險。

## 待辦

- [x] 固定 IP 納入堆疊（16:01 完成）
- [x] R1 驗收 Issue #21（15:34 通過）

<!-- 24in -->
