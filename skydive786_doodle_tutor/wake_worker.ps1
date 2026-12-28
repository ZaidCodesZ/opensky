$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Speech

$culture = [System.Globalization.CultureInfo]::GetCultureInfo('en-US')
$r = New-Object System.Speech.Recognition.SpeechRecognitionEngine($culture)

$wakeChoices = New-Object System.Speech.Recognition.Choices
$wakeChoices.Add([string[]]@(
  'skydive seven eight six',
  'sky dive seven eight six',
  'skydive 786',
  'sky dive 786',
  'skydive seven eighty six',
  'hey skydive seven eight six',
  'ok skydive seven eight six',
  'okay skydive seven eight six',
  'hey skydive 786',
  'okay skydive 786',
  'skydive seven eight six please'
))

$gbExact = New-Object System.Speech.Recognition.GrammarBuilder($wakeChoices)
$gbExact.Culture = $culture
$gWakeExact = New-Object System.Speech.Recognition.Grammar($gbExact)
$gWakeExact.Name = 'wake'

$gbTail = New-Object System.Speech.Recognition.GrammarBuilder
$gbTail.Culture = $culture
$gbTail.Append($wakeChoices)
$gbTail.AppendWildcard()
$gWakeTail = New-Object System.Speech.Recognition.Grammar($gbTail)
$gWakeTail.Name = 'wake'

$gbLeadTail = New-Object System.Speech.Recognition.GrammarBuilder
$gbLeadTail.Culture = $culture
$gbLeadTail.AppendWildcard()
$gbLeadTail.Append($wakeChoices)
$gbLeadTail.AppendWildcard()
$gWakeMid = New-Object System.Speech.Recognition.Grammar($gbLeadTail)
$gWakeMid.Name = 'wake'

$gDict = New-Object System.Speech.Recognition.DictationGrammar
$gDict.Name = 'dict'

$r.LoadGrammar($gWakeExact)
$r.LoadGrammar($gWakeTail)
$r.LoadGrammar($gWakeMid)
$r.LoadGrammar($gDict)

Write-Output 'READY'
[Console]::Out.Flush()

while ($null -ne ($line = [Console]::In.ReadLine())) {
  $wav = $line.Trim()
  if ($wav -eq 'QUIT') { break }
  if (-not $wav -or -not (Test-Path -LiteralPath $wav)) {
    Write-Output 'HIT=False|CONF=0.00|TEXT=missing'
    [Console]::Out.Flush()
    continue
  }
  $hit = $false
  $bestConf = 0.0
  $texts = New-Object System.Collections.Generic.List[string]
  try {
    $r.SetInputToWaveFile($wav)
    for ($i = 0; $i -lt 6; $i++) {
      try {
        $res = $r.Recognize()
      } catch {
        break
      }
      if ($null -eq $res) { break }
      $gn = $res.Grammar.Name
      $c = [double]$res.Confidence
      $txt = $res.Text
      $texts.Add("$gn`:$($c.ToString('F2')):$txt")
      if ($gn -eq 'wake' -and $c -ge 0.40) {
        $hit = $true
        if ($c -gt $bestConf) { $bestConf = $c }
      }
      if ($r.AudioState -eq [System.Speech.Recognition.AudioState]::Stopped) { break }
    }
    $r.SetInputToNull()
  } catch {
    $texts.Add("err:" + $_.Exception.Message)
  }
  Write-Output ("HIT=" + $hit + "|CONF=" + $bestConf.ToString('F2') + "|TEXT=" + ($texts -join ' ; '))
  [Console]::Out.Flush()
}
$r.Dispose()
