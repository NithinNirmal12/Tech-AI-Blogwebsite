(function () {
  var base = (document.currentScript && document.currentScript.dataset.base) || "";
  var root = document.documentElement;

  var btn = document.getElementById("theme");
  if (btn) {
    btn.addEventListener("click", function () {
      var dark = root.dataset.theme === "dark" ||
        (!root.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches);
      var next = dark ? "light" : "dark";
      root.dataset.theme = next;
      try { localStorage.setItem("theme", next); } catch (e) {}
    });
  }

  var q = document.getElementById("q");
  if (!q) return;
  var list = document.getElementById("results");
  var status = document.getElementById("status");
  var posts = [];

  function show() {
    var term = q.value.trim().toLowerCase();
    var hits = posts.filter(function (p) {
      return (p.t + " " + p.s + " " + p.c).toLowerCase().indexOf(term) !== -1;
    });
    list.textContent = "";
    status.textContent = term
      ? (hits.length ? hits.length + (hits.length === 1 ? " result" : " results") : "No posts match. Try a different word or topic.")
      : "";
    hits.forEach(function (p) {
      var li = document.createElement("li");
      var time = document.createElement("time");
      time.textContent = p.d;
      var box = document.createElement("div");
      var h = document.createElement("h3");
      var a = document.createElement("a");
      a.href = p.u;
      a.textContent = p.t;
      h.appendChild(a);
      var s = document.createElement("p");
      s.textContent = p.s;
      box.appendChild(h);
      box.appendChild(s);
      var tag = document.createElement("span");
      tag.className = "tag";
      tag.textContent = p.c;
      li.appendChild(time);
      li.appendChild(box);
      li.appendChild(tag);
      list.appendChild(li);
    });
  }

  var start = new URLSearchParams(location.search).get("q");
  if (start) q.value = start;
  fetch(base + "/search.json")
    .then(function (r) { return r.json(); })
    .then(function (data) { posts = data; show(); })
    .catch(function () {
      status.textContent = "Search could not load. Preview the site with: python build.py --serve";
    });
  q.addEventListener("input", show);
})();
