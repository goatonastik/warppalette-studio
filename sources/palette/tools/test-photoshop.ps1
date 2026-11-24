param([string]$Python = 'python')
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Join-Path $PSScriptRoot '..')
$work = Join-Path $PWD.Path ('build/photoshop-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $work | Out-Null
@'
from pathlib import Path
import sys
from PIL import Image
work = Path(sys.argv[1])
extended = Path("examples/Sample-Palette.act").read_bytes()
(work / "legacy.act").write_bytes(extended[:768])
image = Image.new("P", (16, 16))
image.putpalette([level for level in range(256) for _ in range(3)])
image.putdata(list(range(256)))
image.save(work / "indexed.png")
'@ | & $Python - $work
if ($LASTEXITCODE -ne 0) { throw 'Could not prepare Photoshop test files.' }

$photo = New-Object -ComObject 'Photoshop.Application'
$projectJson = ConvertTo-Json -Compress ($PWD.Path.Replace('\','/'))
$workJson = ConvertTo-Json -Compress ($work.Replace('\','/'))
$script = @"
(function () {
    var project = $projectJson;
    var work = $workJson;
    var rgba = app.open(new File(project + "/examples/Sample-Cel.png"));
    try {
        if (rgba.width.as("px") != 640 || rgba.height.as("px") != 560 || rgba.mode != DocumentMode.RGB)
            throw new Error("Unexpected PNG dimensions or mode");
        rgba.saveAs(new File(work + "/rgba.png"), new PNGSaveOptions(), true);
    } finally {
        rgba.close(SaveOptions.DONOTSAVECHANGES);
    }
    var files = [project + "/examples/Sample-Palette.act", work + "/legacy.act"];
    var typeId = stringIDToTypeID;
    for (var i = 0; i < files.length; i++) {
        var doc = app.open(new File(work + "/indexed.png"));
        try {
            if (doc.mode != DocumentMode.INDEXEDCOLOR)
                throw new Error("Indexed fixture opened in wrong mode");
            var property = new ActionReference();
            property.putProperty(typeId("color"), typeId("colorTable"));
            var change = new ActionDescriptor();
            change.putReference(typeId("null"), property);
            change.putPath(typeId("to"), new File(files[i]));
            executeAction(typeId("set"), change, DialogModes.NO);
            doc.saveAs(new File(work + "/act_" + i + ".png"), new PNGSaveOptions(), true);
        } finally {
            doc.close(SaveOptions.DONOTSAVECHANGES);
        }
    }
    return "Photoshop " + app.version + " loaded the RGBA PNG and both ACT formats";
}())
"@
$photo.DoJavaScript($script)
@'
from pathlib import Path
import sys
from PIL import Image
work = Path(sys.argv[1])
with Image.open("examples/Sample-Cel.png") as reference, Image.open(work / "rgba.png") as actual:
    if actual.size != reference.size or actual.getchannel("A").tobytes() != reference.getchannel("A").tobytes():
        raise AssertionError("The Photoshop PNG round-trip changed dimensions or alpha.")
extended = Path("examples/Sample-Palette.act").read_bytes()
count = int.from_bytes(extended[768:770], "big")
for i in range(2):
    with Image.open(work / f"act_{i}.png") as actual:
        if bytes(actual.getpalette()[:count*3]) != extended[:count*3]:
            raise AssertionError(f"Photoshop changed palette RGB order for ACT fixture {i}.")
print("Photoshop round-tripped alpha bytes and both ACT palette RGB orders.")
'@ | & $Python - $work
if ($LASTEXITCODE -ne 0) { throw 'Photoshop output did not match the fixtures.' }
