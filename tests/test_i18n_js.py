"""Optional locale unit checks in Node (no browser dependency or personal data)."""
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestLanguageJS(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node is optional")
    def test_preference_and_interpolation(self):
        script = r"""
const assert = require("node:assert/strict");
const vm = require("node:vm"), fs = require("node:fs");
const code = fs.readFileSync("rewind/web/i18n.js","utf8");
let pref = {};
const make = url => vm.createContext({
  URL, location:{href:url},
  document:{documentElement:{}},
  localStorage:{getItem:k=>pref[k],setItem:(k,v)=>pref[k]=v}
});
function run(url, assertions) {
  const ctx=make(url); vm.runInContext(code,ctx);
  vm.runInContext(assertions,ctx);
  return ctx;
}
let ctx=run("http://127.0.0.1:8765/#/ajouter",
  'if(LANGUAGE!=="fr"||trText("Bienvenue dans Rewind")!=="Bienvenue dans Rewind") throw Error("French default");');
assert.equal(ctx.document.documentElement.lang,"fr");
ctx=run("http://127.0.0.1:8765/?lang=en#/ajouter",
  'if(LANGUAGE!=="en"||trText("Bienvenue dans Rewind")!=="Welcome to Rewind") throw Error("English switch");' +
  'if(trText("How {0}")!=="How {0}"||trText("Comment obtenir l\'export {0}","{0}")!=="How to get your {0} export") throw Error("Interpolation");' +
  'if(englishProvider({key:"spotify",have:{n_files:7},url:"test"}).have.n_files!==7) throw Error("Data overwritten");' +
  'if(!localizedUrl("http://127.0.0.1:8766/?retour=8765#/").includes("retour=8765&lang=en")) throw Error("Demo language");');
assert.equal(ctx.document.documentElement.lang,"en");
run("http://127.0.0.1:8765/#/ajouter",'if(LANGUAGE!=="en") throw Error("Preference not saved");');
run("http://127.0.0.1:8765/?lang=invalid",'if(LANGUAGE!=="en") throw Error("Invalid locale");');
run("http://127.0.0.1:8765/?lang=fr",'if(LANGUAGE!=="fr") throw Error("Return to French");');
"""
        subprocess.run(["node", "-e", script], cwd=ROOT, check=True)

    @unittest.skipUnless(shutil.which("node"), "Node is optional")
    def test_remaining_net_margin(self):
        script = r"""
const assert = require("node:assert/strict");
const vm = require("node:vm"), fs = require("node:fs");
const ctx = vm.createContext({URL, location:{href:"http://localhost/?lang=en"}, document:{documentElement:{}}});
vm.runInContext(fs.readFileSync("rewind/web/i18n.js", "utf8"),ctx);
vm.runInContext(`if(remainingMargin("ok",0.25)!==0.75 || remainingMargin("ok",1)!==0 || remainingMargin("ok",1.25)!==-0.25 || remainingMargin("ok",-0.25)!==1.25 || remainingMargin("nulle",0.25)!==null || remainingMargin("sans_donnees",0.25)!==null || remainingMargin("ok",null)!==null || remainingMargin("ok",NaN)!==null) throw Error("Net margin semantics");`,ctx);
"""
        subprocess.run(["node", "-e", script], cwd=ROOT, check=True)

    @unittest.skipUnless(shutil.which("node"), "Node is optional")
    def test_syntax(self):
        for name in ("i18n.js", "app.js"):
            subprocess.run(["node", "--check", str(ROOT / "rewind/web" / name)], check=True)
