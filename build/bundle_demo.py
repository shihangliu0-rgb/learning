import re
css = open("build/demo/app.css").read()
js  = open("build/demo/app.js").read()
tpl = open("build/demo/index.template.html").read()
three = open("/tmp/pkg/package/build/three.min.js").read()

# guard: never allow a literal </script> inside inline scripts
for blob in (js, three):
    assert "</script" not in blob.lower()

html = tpl.replace("/*__CSS__*/", css).replace("/*__THREE__*/", three).replace("/*__APP__*/", js)
out = "waste-sorting-robot-3d-demo.html"
open(out, "w").write(html)
print(out, round(len(html)/1024), "KB")
