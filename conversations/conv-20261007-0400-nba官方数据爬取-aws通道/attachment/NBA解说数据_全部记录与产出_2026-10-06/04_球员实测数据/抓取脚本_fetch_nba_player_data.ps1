$ErrorActionPreference = 'Stop'
$workspace = 'C:\Users\qingl\Documents\ChatGPT\New project'
$packageRoot = Join-Path $workspace 'NBA解说数据_全部记录与产出_2026-10-06'
$outputRoot = Join-Path $packageRoot '04_球员实测数据'
$rawRoot = Join-Path $outputRoot 'raw'
New-Item -ItemType Directory -Path $rawRoot -Force | Out-Null
$seasonYear = 2026
$seasonLabel = '2025-26'
$retrievedAt = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
$utf8 = New-Object System.Text.UTF8Encoding($true)
function Write-Utf8([string]$Path, [string]$Content) {
    [System.IO.File]::WriteAllText($Path, $Content, $utf8)
}
function Get-JsonFromUrl([string]$Url, [string]$Path) {
    curl.exe -L --max-time 45 -A 'Mozilla/5.0' -sS -o $Path $Url
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $Path)) { throw "请求失败：$Url" }
    try { return Get-Content -Raw -LiteralPath $Path | ConvertFrom-Json } catch { throw "JSON 解析失败：$Url" }
}
function To-Number([object]$Value) {
    if ($null -eq $Value -or "$Value" -eq '' -or "$Value" -eq '--') { return $null }
    $number = 0.0
    if ([double]::TryParse("$Value", [Globalization.NumberStyles]::Any, [Globalization.CultureInfo]::InvariantCulture, [ref]$number)) { return $number }
    return $null
}
function Split-MadeAttempted([object]$Value) {
    $text = "$Value"
    $parts = $text -split '-'
    if ($parts.Count -eq 2) { return @((To-Number $parts[0]), (To-Number $parts[1])) }
    return @($null, $null)
}
function Get-Value([object]$Record, [string]$Label) {
    if ($null -eq $Record -or $null -eq $Record.stats -or $null -eq $script:AverageLabels) { return $null }
    $index = [array]::IndexOf([array]$script:AverageLabels, $Label)
    if ($index -lt 0 -or $index -ge @($Record.stats).Count) { return $null }
    return $Record.stats[$index]
}

$teams = @(
    [PSCustomObject]@{ Key = 'HOU'; Name = 'Houston Rockets'; Slug = 'houston-rockets'; RosterUrl = 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/hou/roster' },
    [PSCustomObject]@{ Key = 'DAL'; Name = 'Dallas Mavericks'; Slug = 'dallas-mavericks'; RosterUrl = 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/dal/roster' }
)
$allRows = New-Object 'System.Collections.Generic.List[object]'
$rawStatsFiles = New-Object 'System.Collections.Generic.List[string]'
foreach ($team in $teams) {
    $rosterPath = Join-Path $rawRoot ("roster_{0}.json" -f $team.Key)
    $roster = Get-JsonFromUrl $team.RosterUrl $rosterPath
    foreach ($athlete in $roster.athletes) {
        $statsPath = Join-Path $rawRoot ("stats_{0}.json" -f $athlete.id)
        $stats = Get-JsonFromUrl ("https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/athletes/{0}/stats" -f $athlete.id) $statsPath
        $rawStatsFiles.Add((Split-Path -Leaf $statsPath))
        $averages = @($stats.categories | Where-Object { $_.name -eq 'averages' })[0]
        $script:AverageLabels = if ($null -ne $averages) { @($averages.labels) } else { @() }
        $seasonRecords = @()
        if ($null -ne $averages) { $seasonRecords = @($averages.statistics | Where-Object { $_.season.year -eq $seasonYear }) }
        $record = @($seasonRecords | Where-Object { $_.teamSlug -eq $team.Slug }) | Select-Object -First 1
        if ($null -eq $record) { $record = @($seasonRecords | Sort-Object { -(To-Number (Get-Value $_ 'GP')) }) | Select-Object -First 1 }
        $fg = if ($null -ne $record) { Split-MadeAttempted (Get-Value $record 'FG') } else { @($null, $null) }
        $three = if ($null -ne $record) { Split-MadeAttempted (Get-Value $record '3PT') } else { @($null, $null) }
        $ft = if ($null -ne $record) { Split-MadeAttempted (Get-Value $record 'FT') } else { @($null, $null) }
        $fga = $fg[1]
        $efg = $null
        if ($null -ne $fga -and $fga -gt 0) { $efg = [math]::Round((($fg[0] + 0.5 * $three[0]) / $fga) * 100, 1) }
        $heightIn = To-Number $athlete.height
        $weightLb = To-Number $athlete.weight
        $allRows.Add([PSCustomObject]@{
            team = $team.Key
            team_name = $team.Name
            player_id = $athlete.id
            player_name = $athlete.fullName
            position = $athlete.position.abbreviation
            jersey = $athlete.jersey
            age = $athlete.age
            height_cm = if ($null -ne $heightIn) { [math]::Round($heightIn * 2.54, 1) } else { $null }
            weight_kg = if ($null -ne $weightLb) { [math]::Round($weightLb * 0.45359237, 1) } else { $null }
            stat_season = $seasonLabel
            stat_team = if ($null -ne $record) { $record.teamSlug } else { $null }
            stat_scope = if ($null -ne $record) { 'ESPN 2025-26 regular-season team row' } else { 'No 2025-26 regular-season row returned' }
            gp = if ($null -ne $record) { To-Number (Get-Value $record 'GP') } else { $null }
            gs = if ($null -ne $record) { To-Number (Get-Value $record 'GS') } else { $null }
            min_per_game = if ($null -ne $record) { To-Number (Get-Value $record 'MIN') } else { $null }
            pts_per_game = if ($null -ne $record) { To-Number (Get-Value $record 'PTS') } else { $null }
            reb_per_game = if ($null -ne $record) { To-Number (Get-Value $record 'REB') } else { $null }
            ast_per_game = if ($null -ne $record) { To-Number (Get-Value $record 'AST') } else { $null }
            stl_per_game = if ($null -ne $record) { To-Number (Get-Value $record 'STL') } else { $null }
            blk_per_game = if ($null -ne $record) { To-Number (Get-Value $record 'BLK') } else { $null }
            tov_per_game = if ($null -ne $record) { To-Number (Get-Value $record 'TO') } else { $null }
            fg_made_per_game = $fg[0]
            fg_attempted_per_game = $fg[1]
            fg_pct = if ($null -ne $record) { To-Number (Get-Value $record 'FG%') } else { $null }
            three_made_per_game = $three[0]
            three_attempted_per_game = $three[1]
            three_pct = if ($null -ne $record) { To-Number (Get-Value $record '3P%') } else { $null }
            ft_made_per_game = $ft[0]
            ft_attempted_per_game = $ft[1]
            ft_pct = if ($null -ne $record) { To-Number (Get-Value $record 'FT%') } else { $null }
            oreb_per_game = if ($null -ne $record) { To-Number (Get-Value $record 'OR') } else { $null }
            dreb_per_game = if ($null -ne $record) { To-Number (Get-Value $record 'DR') } else { $null }
            efg_pct_derived = $efg
            source_roster_url = $team.RosterUrl
            source_stats_url = "https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/athletes/$($athlete.id)/stats"
            retrieved_at_utc = $retrievedAt
        })
    }
}
$rows = @($allRows | Sort-Object team, @{Expression='pts_per_game';Descending=$true}, player_name)
$csvPath = Join-Path $outputRoot '火箭_独行侠_球员实测数据_2025-26常规赛.csv'
$jsonPath = Join-Path $outputRoot '火箭_独行侠_球员实测数据_2025-26常规赛.json'
$mdPath = Join-Path $outputRoot '火箭_独行侠_球员实测数据_2025-26常规赛.md'
$rows | Export-Csv -LiteralPath $csvPath -NoTypeInformation -Encoding UTF8
Write-Utf8 $jsonPath (@{ season = $seasonLabel; season_type = 'Regular Season'; source = 'ESPN public NBA roster and athlete statistics APIs'; retrieved_at_utc = $retrievedAt; teams = @('HOU','DAL'); rows = $rows } | ConvertTo-Json -Depth 8)
$lines = New-Object System.Text.StringBuilder
[void]$lines.AppendLine("# 火箭与独行侠球员实测数据（$seasonLabel 常规赛）")
[void]$lines.AppendLine('')
[void]$lines.AppendLine("抓取时间：$retrievedAt（UTC）")
[void]$lines.AppendLine('数据口径：当前（2026-27 季前）火箭和独行侠官方公开名单中的球员；统计值为 ESPN 公开 NBA 球员统计接口返回的最近完整赛季 2025-26 常规赛数据。无该赛季记录的球员保留在表中并标记为空。')
[void]$lines.AppendLine('注意：身高和体重由英制换算为厘米和千克；eFG% 为根据官方返回的 FGM/FGA 与 3PM 推导值。加速度、起跳高度、地面反作用力、关节力矩、真实接触力等不在公开接口中，未填入或估算。')
[void]$lines.AppendLine('')
[void]$lines.AppendLine('来源：')
[void]$lines.AppendLine('- ESPN 球队名单接口：`https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/{hou|dal}/roster`')
[void]$lines.AppendLine('- ESPN 球员统计接口：`https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/athletes/{player_id}/stats`')
[void]$lines.AppendLine('')
[void]$lines.AppendLine('| 球队 | 球员 | 位置 | 年龄 | 身高(cm) | 体重(kg) | GP | 首发 | 时间 | 得分 | 篮板 | 助攻 | 抢断 | 盖帽 | 失误 | FG% | 3P% | FT% | eFG%* | 数据状态 |')
[void]$lines.AppendLine('|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|')
foreach ($row in $rows) {
    $status = if ($null -ne $row.gp) { $row.stat_team } else { '无2025-26记录' }
    $values = @($row.team,$row.player_name,$row.position,$row.age,$row.height_cm,$row.weight_kg,$row.gp,$row.gs,$row.min_per_game,$row.pts_per_game,$row.reb_per_game,$row.ast_per_game,$row.stl_per_game,$row.blk_per_game,$row.tov_per_game,$row.fg_pct,$row.three_pct,$row.ft_pct,$row.efg_pct_derived,$status)
    [void]$lines.AppendLine('| ' + (($values | ForEach-Object { if ($null -eq $_) { '' } else { "$($_)".Replace('|','/') } }) -join ' | ') + ' |')
}
[void]$lines.AppendLine('')
[void]$lines.AppendLine('* eFG% = (FGM + 0.5 × 3PM) / FGA；这是根据接口返回的每场 FGM-FGA 与 3PM 推导的派生字段。')
[void]$lines.AppendLine('')
[void]$lines.AppendLine('字段说明：`GP` 出场场次；`GS` 首发场次；`MIN` 场均分钟；`PTS/REB/AST/STL/BLK/TO` 分别为场均得分、篮板、助攻、抢断、盖帽、失误；投篮命中率字段单位为百分比。')
Write-Utf8 $mdPath $lines.ToString()
$dictionary = @'
# 球员实测数据字段说明

| 字段 | 含义 | 来源/计算 |
|---|---|---|
| team/player_name/player_id | 当前名单中的球队、球员和 ESPN ID | ESPN roster |
| age/height_cm/weight_kg/position | 身体资料和位置 | ESPN roster；身高、体重由英制换算 |
| gp/gs/min_per_game | 出场、首发和场均时间 | ESPN averages，2025-26 常规赛 |
| pts/reb/ast/stl/blk/tov_per_game | 场均比赛事件统计 | ESPN averages，2025-26 常规赛 |
| fg/three/ft | 命中数-出手数与命中率 | ESPN averages，2025-26 常规赛 |
| efg_pct_derived | 有效命中率 | 根据 ESPN 返回的 FGM/FGA、3PM 推导 |
| stat_team/stat_scope | 统计对应球队和行级口径 | ESPN 返回的球队赛季记录 |
| source_* / retrieved_at_utc | 可复核的来源和抓取时间 | 本次抓取元数据 |

本表是网站公开统计“实测/记录值”，不是实验室运动生物力学测量。公开接口没有提供地面反作用力、最大加速度、起跳高度、关节力矩或接触力；这些字段不应从本表推断为真实测量结果。
'@
Write-Utf8 (Join-Path $outputRoot '字段说明与数据边界.md') $dictionary.Trim()
[PSCustomObject]@{ Rows = $rows.Count; With2025_26Stats = @($rows | Where-Object { $null -ne $_.gp }).Count; RawFiles = $rawStatsFiles.Count; RetrievedAtUtc = $retrievedAt }
