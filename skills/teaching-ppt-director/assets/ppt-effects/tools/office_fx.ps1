# Optional desktop PowerPoint adapter. Only writes a new PPTX. No macros.
[CmdletBinding()]
param(
 [string]$Source,[string]$Destination,[int]$Slide=1,[string]$ObjectName,
 [string]$Name,[ValidateSet('Animation','Transition','LegacyObject')][string]$Mode='Animation',
 [ValidateSet('click','with','after')][string]$Start='click',
 [ValidateRange(0.01,120)][double]$Seconds=.65,
 [ValidateRange(0,120)][double]$Delay=0,[switch]$ExitEffect,
 [string]$TriggerName,[switch]$List,[switch]$CheckOnly
)
$ErrorActionPreference='Stop'
$path=if($Mode -eq 'Animation'){'msoanimeffect.json'}else{'ppentryeffect.json'}
$data=Get-Content -LiteralPath (Join-Path $PSScriptRoot "fxdata/$path") -Raw -Encoding UTF8|ConvertFrom-Json
if($List){$data.psobject.properties|Select-Object Name,Value;return}
$entry=$data.psobject.properties[$Name]
if(!$entry -or $Name -in @('ppEffectMixed','msoAnimEffectCustom')){throw 'Use a named effect. Mixed and Custom are not standalone presets.'}
if($CheckOnly) { 'Index only: '+$Name+' = '+$entry.Value;return }
$infile=(Resolve-Path -LiteralPath $Source).Path
$outfile=[System.IO.Path]::GetFullPath($Destination)
if([IO.Path]::GetExtension($infile) -ne '.pptx' -or [IO.Path]::GetExtension($outfile) -ne '.pptx' -or (Test-Path -LiteralPath $outfile)){throw 'Use an existing .pptx and a NEW .pptx file name.'}
$power=$null;$book=$null
try{
 $power=New-Object -ComObject PowerPoint.Application
 if($power.Name -notlike '*PowerPoint*'){throw 'Microsoft PowerPoint desktop required.'}
 $book=$power.Presentations.Open($infile,-1,0,0)
 $p=$book.Slides.Item($Slide)
 if($Mode -eq 'Transition'){
  $p.SlideShowTransition.EntryEffect=[int]$entry.Value
  if($p.SlideShowTransition.EntryEffect -ne $entry.Value){throw 'Rejected transition'}
  $p.SlideShowTransition.Duration=[single]$Seconds
 }else{
  if(!$ObjectName){throw 'Specify ObjectName'}
  $shape=$p.Shapes.Item($ObjectName)
  if($Mode -eq 'LegacyObject'){
   $shape.AnimationSettings.Animate=-1
   $shape.AnimationSettings.EntryEffect=[int]$entry.Value
   if($shape.AnimationSettings.EntryEffect -ne $entry.Value){throw 'Unsupported legacy setting'}
  }else{
   $how=@{click=1;with=2;after=3}[$Start]
   if($TriggerName){
    $target=$p.Shapes.Item($TriggerName)
    $seq=$p.TimeLine.InteractiveSequences.Add()
    $anim=$seq.AddEffect($shape,[int]$entry.Value,0,4)
    $anim.Timing.TriggerShape=$target
   }else{$anim=$p.TimeLine.MainSequence.AddEffect($shape,[int]$entry.Value,0,$how)}
   if($ExitEffect){$anim.Exit=-1}
   if($anim.EffectType -ne $entry.Value){throw 'Unsupported for this shape or this Office version'}
   if($entry.Value -notin 83,84,85){$anim.Timing.Duration=[single]$Seconds}
   $anim.Timing.TriggerDelayTime=[single]$Delay
  }
 }
 $book.SaveCopyAs($outfile,24);$outfile
}finally{
 if($book){$book.Close()}
 if($power){[void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($power)}
}
