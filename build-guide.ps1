# 把 Wulabel 仓库里的 docs/使用教程-详细版.md 生成官网的 guide.html。
# 默认 Wulabel 仓库和本仓库放在同一个上级目录（../xlabel），不在的话用 -Md 指定教程路径。
# 用法：powershell -ExecutionPolicy Bypass -File build-guide.ps1
# 只认教程里用到的 Markdown：## / ### 标题、- 和 1. 列表（可嵌套）、表格、> 提示、**粗体**、`代码`、链接。
# 「**【截图 …】**」行和「附录二：截图清单」不上官网。页头、页脚沿用现有 guide.html。

param(
    [string]$Md = (Join-Path $PSScriptRoot "..\xlabel\docs\使用教程-详细版.md"),
    [string]$Out = (Join-Path $PSScriptRoot "guide.html")
)

$ErrorActionPreference = "Stop"
$enc = New-Object Text.UTF8Encoding $false
$lines = [IO.File]::ReadAllLines($Md, $enc)

# 还没进安装包的功能，标题后面加「下一版」标签；正式发布新版后清空这两个列表
$newH2 = @()
$newH3 = @()
# 这些小节后面放示例图
$figures = @{
    "4.1"  = '<figure class="fig"><img src="images/guide/data-examples.jpg" alt="巡检场景示例图片"><figcaption>示例：导入的巡检场景图片——消防通道违停、电动车进电梯、未戴安全帽、宠物入内、吸烟、烟雾火情等。</figcaption></figure>'
    "5.3"  = '<figure class="fig"><img src="images/guide/label-annotate.jpg" alt="标注示意：画框并给框选类别"><figcaption>标注示意：在图上画框、给每个框选类别。图中一张工地照同时标了「未戴安全帽」（红）和「安全帽」（绿）两个类别。</figcaption></figure>'
    "12.1" = '<figure class="fig"><img src="images/guide/prelabel.jpg" alt="模型预标注示意"><figcaption>预标注示意：模型自动把目标框出来，你只需审核、改掉少数错的。图为「违停车辆」检测结果。</figcaption></figure>'
}
$badge = '<span class="new">下一版</span>'
$kbdRe = '^(Ctrl\+[A-Z]|Shift|[A-Z]|1–9|Enter|Esc|Del|退格|空格|退格鍵|空白鍵|Backspace|Rücktaste|Retroceso|Retour arrière|Space|スペース|Spasi)$'

function Inline([string]$s) {
    $s = $s.Replace("&", "&amp;").Replace("<", "&lt;").Replace(">", "&gt;")
    $s = [regex]::Replace($s, '&lt;(https?://[^&\s]+)&gt;', '<a href="$1" target="_blank" rel="noopener">$1</a>')
    $s = [regex]::Replace($s, '`([^`]+)`', '<code>$1</code>')
    $s = [regex]::Replace($s, '\*\*([^*]+)\*\*', [Text.RegularExpressions.MatchEvaluator] {
            param($m)
            $t = $m.Groups[1].Value
            if ($t -cmatch $kbdRe) { "<span class=`"kbd`">$t</span>" } else { "<strong>$t</strong>" }
        })
    $s = [regex]::Replace($s, '\[([^\]]+)\]\(([^)]+)\)', [Text.RegularExpressions.MatchEvaluator] {
            param($m)
            $t = $m.Groups[1].Value; $u = $m.Groups[2].Value
            if ($u -match '^https?://') { "<a href=`"$u`" target=`"_blank`" rel=`"noopener`">$t</a>" }
            elseif ($u -match '^#(\d+)-') { "<a href=`"#s$($Matches[1])`">$t</a>" }
            elseif ($u -match '^#附录一') { "<a href=`"#keys`">$t</a>" }
            else { $t }
        })
    return $s
}

$sb = New-Object Text.StringBuilder
$toc = New-Object Collections.Generic.List[string]
$para = New-Object Collections.Generic.List[string]
$lists = New-Object Collections.Generic.List[object]   # @{ indent; tag }
$inTable = $false; $tableHead = $true; $inNote = $false
$pendingFig = $null

function Emit([string]$s) { [void]$sb.AppendLine($s) }
function FlushPara {
    if ($para.Count) { Emit ("<p>" + (Inline ($para -join "")) + "</p>"); $para.Clear() }
}
function CloseTable { if ($script:inTable) { Emit "</tbody></table></div>"; $script:inTable = $false } }
function CloseNote { if ($script:inNote) { Emit "</div>"; $script:inNote = $false } }
function CloseLists([int]$toIndent = -1) {
    while ($lists.Count -and $lists[$lists.Count - 1].indent -gt $toIndent) {
        Emit ("</li></" + $lists[$lists.Count - 1].tag + ">")
        $lists.RemoveAt($lists.Count - 1)
    }
}
function FlushAll { FlushPara; CloseTable; CloseNote; CloseLists }

$start = [Array]::FindIndex($lines, [Predicate[string]] { param($l) $l -match '^## 1\. ' })
for ($i = $start; $i -lt $lines.Length; $i++) {
    $l = $lines[$i]
    if ($l -match '^## 附录二') { break }
    if ($l -match '^\*\*【截图') { continue }
    # 教程里的截图：中文界面，只放在简体中文页面
    if ($l -match '^!\[([^\]]*)\]\(([^)]+)\)$') { FlushAll; Emit ("<!--zh-only--><figure class=`"fig`"><img src=`"$($Matches[2])`" alt=`"$($Matches[1])`"><figcaption>$($Matches[1])</figcaption></figure><!--/zh-only-->"); continue }
    if ($l -eq '---') { FlushAll; continue }

    if ($l -match '^(#{2,3}) (.+)$') {
        FlushAll
        if ($pendingFig) { Emit $pendingFig; $pendingFig = $null }
        $level = $Matches[1].Length; $title = $Matches[2]
        if ($level -eq 2) {
            if ($title -match '^(\d+)\. (.+)$') {
                $n = $Matches[1]; $t = $Matches[2]
                $b = if ($newH2 -contains $n) { $badge } else { "" }
                Emit ("<h2 id=`"s$n`"><span class=`"num`">" + $n.PadLeft(2, '0') + "</span> " + (Inline $t) + "$b</h2>")
                $toc.Add("<li><a href=`"#s$n`">$t</a></li>")
            }
            else {
                $t = $title -replace '^附录一：', ''
                Emit ("<h2 id=`"keys`">" + (Inline $t) + "</h2>")
                $toc.Add("<li><a href=`"#keys`">$t</a></li>")
            }
        }
        else {
            $num = if ($title -match '^(\d+\.\d+) ') { $Matches[1] } else { "" }
            $b = if ($num -and ($newH3 -contains $num)) { $badge } else { "" }
            $id = if ($num) { " id=`"s$($num.Replace('.', '-'))`"" } else { "" }
            Emit ("<h3$id>" + (Inline $title) + "$b</h3>")
            if ($num -and $figures.ContainsKey($num)) { $pendingFig = $figures[$num] }
        }
        continue
    }

    if ($l.Trim() -eq '') { FlushPara; CloseTable; CloseNote; continue }

    if ($l -match '^\s*\|') {
        FlushPara
        $cells = $l.Trim().Trim('|').Split('|') | ForEach-Object { $_.Trim() }
        if ($cells[0] -match '^-+$') { continue }
        if (-not $inTable) {
            Emit '<div class="tbl"><table><thead><tr>'
            Emit (($cells | ForEach-Object { "<th>" + (Inline $_) + "</th>" }) -join "")
            Emit '</tr></thead><tbody>'
            $inTable = $true
        }
        else {
            Emit ("<tr>" + (($cells | ForEach-Object { "<td>" + (Inline $_) + "</td>" }) -join "") + "</tr>")
        }
        continue
    }
    CloseTable

    if ($l -match '^(\s*)(-|\d+\.) (.*)$') {
        FlushPara; CloseNote
        $indent = $Matches[1].Length; $tag = if ($Matches[2] -eq '-') { "ul" } else { "ol" }; $text = $Matches[3]
        CloseLists $indent
        if ($lists.Count -and $lists[$lists.Count - 1].indent -eq $indent) {
            if ($lists[$lists.Count - 1].tag -eq $tag) { Emit "</li><li>" }
            else { CloseLists ($indent - 1); Emit "<$tag><li>"; $lists.Add(@{ indent = $indent; tag = $tag }) }
        }
        else { Emit "<$tag><li>"; $lists.Add(@{ indent = $indent; tag = $tag }) }
        Emit (Inline $text)
        continue
    }

    if ($l -match '^> ?(.*)$') {
        FlushPara; CloseLists
        $t = $Matches[1]
        if (-not $inNote) { Emit '<div class="note">'; $inNote = $true }
        if ($t.Trim()) { Emit ("<p>" + (Inline $t) + "</p>") }
        continue
    }

    if ($l -match '^\s+\S' -and $lists.Count) { FlushPara; Emit ("<p>" + (Inline $l.Trim()) + "</p>"); continue }

    CloseLists
    $para.Add($l.Trim())
}
FlushAll
if ($pendingFig) { Emit $pendingFig }

# 页头、页脚沿用现有 guide.html
$old = [IO.File]::ReadAllText($Out, $enc)
$head = $old.Substring(0, $old.IndexOf('<div class="wrap page">'))
$foot = $old.Substring($old.IndexOf('<footer>'))
$css = @'
  .doc ol ol,.doc ul ul,.doc ol ul,.doc ul ol{margin-top:6px}
  .tbl{margin:14px 0 0;overflow-x:auto;border:1px solid var(--border);border-radius:10px}
  .doc table{border-collapse:collapse;width:100%;font-size:14px}
  .doc th,.doc td{padding:8px 12px;border-bottom:1px solid var(--border);text-align:left;vertical-align:top;color:var(--text-soft)}
  .doc th{background:var(--bg-soft);color:var(--text);font-weight:700;white-space:nowrap}
  .doc tr:last-child td{border-bottom:none}
'@
if ($head -notmatch '\.tbl\{') { $head = $head.Replace("</style>", $css + "</style>") }

# 有「下一版」标签时才在开头加版本说明
$versionNote = if ($newH2.Count -or $newH3.Count) { "    <div class=`"note`"><p><b>版本说明：</b>标了 $badge 的功能已经开发完成、正在测试，会随下一个安装包发布。想先体验可以从<a href=`"https://github.com/xiaowu-iot/wulabel`" target=`"_blank`" rel=`"noopener`">源码</a>构建。</p></div>" } else { "" }

$body = @"
<div class="wrap page">
  <aside class="toc">
    <div class="t">目录</div>
    <ol>
$(($toc | ForEach-Object { "      $_" }) -join "`n")
    </ol>
  </aside>

  <article class="doc">
    <h1>使用教程</h1>
    <p class="lead">按「在哪个页面 → 点哪里 → 填什么 → 看到什么」一步步写，照着做就能从零走到部署。整条流程在本机离线完成，图片和数据不会离开你的电脑（只有你主动用「AI 平台」辅助标注时，才会把图片发给你选的第三方 AI 服务商）。</p>
$versionNote
$($sb.ToString())
    <hr>
    <p style="margin-top:20px">准备好了？<a href="index.html#download">下载 Wulabel</a>，开始标你的第一张图。</p>
  </article>
</div>

"@

[IO.File]::WriteAllText($Out, $head + $body + $foot, $enc)
Write-Host "已生成 $Out（$($toc.Count) 章）"
