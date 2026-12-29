# R2｜把現有主機納入 CloudFormation

> 負責 R2 主機工程師．區域 雪梨 `ap-southeast-2`．完成日期 2026-12-29．對應 Issue #21

## 做了什麼

用 CloudFormation 的**匯入（resource import）**，讓堆疊 `r2-luanti-host` 接管已經在運作的主機和硬碟。沒有建立新主機。

| 資源 | 處理方式 | 負責 |
|---|---|---|
| 主機 `luanti-server` | 已匯入，範本裡叫 `GameHost` | R2 |
| 硬碟 `luanti-server-ebs` | 已匯入，範本裡叫 `GameDisk` | R2 |
| 固定 IP | 尚未納入 | R2 |
| 安全群組 | 範本只引用 ID | R3 |
| IAM 角色、快照排程、兩個 S3 | 不在這份範本管理，角色只引用名稱 | R4 |

範本：[`config/luanti-import.yaml`](config/luanti-import.yaml)。資源 ID 用參數帶入，參數檔不公開。

## 為什麼

- 主機原本是手動建立的，設定沒有寫成檔案。
- 用匯入，不用重建：主機、固定 IP、世界存檔都維持原樣。
- 之後改設定可以先看變更集，確認會動到什麼再執行。

## 過程（2026-12-29，台灣時間）

| 時間 | 事件 |
|---|---|
| 14:17 | 開啟主機的停止保護 |
| 14:39 | 和 R4 確認分工 |
| 15:00 | R3 更換主機的安全群組 |
| 15:02 | R2 進遊戲測試，連線正常 |
| 15:15 | 世界存檔備份，作為匯入前的備份 |
| 15:23 | R1 核對變更集 `import-2` 後同意執行 |
| 15:25:43 | 匯入完成，約 7 秒 |
| 15:27 | R2 進遊戲測試，連線正常 |

匯入前，範本通過 `cfn-lint` 檢查；另用 Codex 審查，範本不用改，操作說明改了 5 條。

## 怎麼做

### 1. 建立變更集

只列出會動到什麼，還沒有匯入。

```bash
aws cloudformation create-change-set --region ap-southeast-2 \
  --stack-name r2-luanti-host --change-set-name import-2 --change-set-type IMPORT \
  --template-body file://config/luanti-import.yaml \
  --parameters file://import-參數.json \
  --resources-to-import file://import-資源.json
```

| 參數 | 用途 |
|---|---|
| `--change-set-type IMPORT` | 指定這次是匯入，不是建立或更新 |
| `--parameters` | 範本各參數的值（不公開） |
| `--resources-to-import` | 指定要匯入哪一台主機、哪一顆硬碟（不公開） |

### 2. 核對變更集

```bash
aws cloudformation describe-change-set --region ap-southeast-2 \
  --stack-name r2-luanti-host --change-set-name import-2 \
  --query 'Changes[].ResourceChange.[Action,LogicalResourceId,PhysicalResourceId]' --output table
```

### 3. 執行匯入

```bash
aws cloudformation execute-change-set --region ap-southeast-2 \
  --stack-name r2-luanti-host --change-set-name import-2
```

### 4. 加上堆疊政策

第一段允許一般更新，第二段禁止透過堆疊更新換掉或刪除主機和硬碟。

```bash
aws cloudformation set-stack-policy --region ap-southeast-2 --stack-name r2-luanti-host \
  --stack-policy-body '{"Statement":[
    {"Effect":"Allow","Principal":"*","Action":"Update:*","Resource":"*"},
    {"Effect":"Deny","Principal":"*","Action":["Update:Replace","Update:Delete"],"Resource":["LogicalResourceId/GameHost","LogicalResourceId/GameDisk"]}]}'
```

### 5. 偏移偵測

比對範本和主機的實際設定，不會改到主機。

```bash
ID=$(aws cloudformation detect-stack-drift --region ap-southeast-2 \
  --stack-name r2-luanti-host --query StackDriftDetectionId --output text)
aws cloudformation describe-stack-drift-detection-status --region ap-southeast-2 \
  --stack-drift-detection-id "$ID" --query DetectionStatus
```

顯示 `DETECTION_COMPLETE` 後再看結果：

```bash
aws cloudformation describe-stack-resource-drifts --region ap-southeast-2 \
  --stack-name r2-luanti-host \
  --query 'StackResourceDrifts[].[LogicalResourceId,StackResourceDriftStatus]' --output table
```

## 結果

| 檢查 | 結果 | 截圖 |
|---|---|---|
| 變更集 | ✅ 2 項匯入，刪除 0、取代 0 | 待補 |
| 堆疊狀態與事件 | ✅ 匯入完成，約 7 秒 | 待補 |
| 刪除堆疊時的保護 | ✅ 主機和硬碟都設 `Retain`，會保留 | 見範本 |
| 堆疊政策 | ✅ 禁止換掉或刪除主機和硬碟 | 待補 |
| 偏移偵測 | ✅ 兩個資源都是 `IN_SYNC` | 待補 |
| 主機狀態 | ✅ 匯入時沒有重開 | 待補 |
| 遊戲連線 | ✅ 15:27 正常，伺服器已連續運作 1 小時 51 分 | [查看](evidence/R2v2-01-game-after-import.png) |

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
| 硬碟的 `Name` 標籤 | 不要改，R4 的每日快照用它找硬碟 |
| 映像檔、子網路 | 不要改，會變成換一台主機 |

## 待辦

- [ ] 固定 IP 納入堆疊，另外約時間
- [ ] R1 驗收 Issue #21

<!-- 24in -->
