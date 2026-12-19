# Opens the report in Microsoft Word, fills in the table of contents and page numbers,
# saves the .docx, and exports a preview PDF to %TEMP% for checking the layout.
param([string]$Docx = (Join-Path $PSScriptRoot "..\EchoVision_Project_Report.docx"))
$Docx = (Resolve-Path $Docx).Path
$pdf = Join-Path $env:TEMP "EchoVision_Project_Report_preview.pdf"
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
  $d = $word.Documents.Open($Docx)
  foreach ($t in $d.TablesOfContents) { $t.Update() }
  $d.Fields.Update() | Out-Null
  foreach ($t in $d.TablesOfContents) { $t.Update() }
  $d.Save()
  $d.SaveAs2($pdf, 17)   # 17 = wdFormatPDF
  "pages: $($d.ComputeStatistics(2))"
  $d.Close(0)
  "saved $Docx"
  "preview $pdf"
} finally {
  $word.Quit()
  [System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
}
