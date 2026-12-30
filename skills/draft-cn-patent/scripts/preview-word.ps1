# Render only DOCX files just generated locally by this tool, in a dedicated Word instance.
param([Parameter(Mandatory=$true)][string]$DocumentPath,[Parameter(Mandatory=$true)][string]$Destination)
$ErrorActionPreference = "Stop"
$word=$null
$doc=$null
try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $word.AutomationSecurity = 3
    $doc = $word.Documents.Open($DocumentPath,$false,$true,$false)
    $doc.ExportAsFixedFormat($Destination,17)
} finally {
    if ($null -ne $doc) { $doc.Close([ref]0); [void][Runtime.InteropServices.Marshal]::ReleaseComObject($doc) }
    if ($null -ne $word) { $word.Quit([ref]0); [void][Runtime.InteropServices.Marshal]::ReleaseComObject($word) }
}

