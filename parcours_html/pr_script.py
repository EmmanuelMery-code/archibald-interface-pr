"""Script de la page de pull request : zoom, déplacement des éléments, exports SVG, PNG, PDF et Mermaid.

Tout est local : aucune bibliothèque externe. Le PDF est écrit à la main (une page, image JPEG du graphique).
"""

SCRIPT_TEMPLATE = r"""
(function () {
  var STEPS = [0.2, 0.25, 0.33, 0.5, 0.67, 0.8, 1, 1.25, 1.5, 2, 3, 4];
  var EXPORT_CSS = __EXPORT_CSS__;
  var NS = "http://www.w3.org/2000/svg";
  var MARGIN = 24;

  function download(blob, name) {
    var link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = name;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(function () { URL.revokeObjectURL(link.href); }, 5000);
  }

  function svgText(svg, w, h) {
    var clone = svg.cloneNode(true);
    clone.setAttribute("xmlns", NS);
    clone.setAttribute("width", w);
    clone.setAttribute("height", h);
    clone.setAttribute("viewBox", "0 0 " + w + " " + h);
    var style = document.createElementNS(NS, "style");
    style.textContent = EXPORT_CSS;
    var back = document.createElementNS(NS, "rect");
    back.setAttribute("x", 0); back.setAttribute("y", 0);
    back.setAttribute("width", w); back.setAttribute("height", h);
    back.setAttribute("fill", "#ffffff");
    clone.insertBefore(back, clone.firstChild);
    clone.insertBefore(style, clone.firstChild);
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + new XMLSerializer().serializeToString(clone);
  }

  function raster(text, w, h, limit, done) {
    var scale = Math.min(3, limit / Math.max(w, h));
    var image = new Image();
    image.onload = function () {
      var canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(w * scale));
      canvas.height = Math.max(1, Math.round(h * scale));
      var context = canvas.getContext("2d");
      context.fillStyle = "#ffffff";
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.drawImage(image, 0, 0, canvas.width, canvas.height);
      done(canvas);
    };
    image.onerror = function () { alert(__EXPORT_ERROR__); };
    image.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(text);
  }

  function pdfBlob(jpeg, pixelW, pixelH, pointW, pointH) {
    var encoder = new TextEncoder();
    var chunks = [];
    var offsets = [];
    var length = 0;
    function add(part) {
      var bytes = typeof part === "string" ? encoder.encode(part) : part;
      chunks.push(bytes);
      length += bytes.length;
    }
    function object(number, body) {
      offsets[number] = length;
      add(number + " 0 obj\n" + body + "\nendobj\n");
    }
    var w = pointW.toFixed(2);
    var h = pointH.toFixed(2);
    add("%PDF-1.4\n");
    object(1, "<< /Type /Catalog /Pages 2 0 R >>");
    object(2, "<< /Type /Pages /Kids [3 0 R] /Count 1 >>");
    object(3, "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 " + w + " " + h + "] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>");
    offsets[4] = length;
    add("4 0 obj\n<< /Type /XObject /Subtype /Image /Width " + pixelW + " /Height " + pixelH +
        " /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length " + jpeg.length + " >>\nstream\n");
    add(jpeg);
    add("\nendstream\nendobj\n");
    var content = "q " + w + " 0 0 " + h + " 0 0 cm /Im0 Do Q";
    object(5, "<< /Length " + content.length + " >>\nstream\n" + content + "\nendstream");
    var xref = length;
    var table = "xref\n0 6\n0000000000 65535 f \n";
    for (var i = 1; i <= 5; i++) {
      table += ("0000000000" + offsets[i]).slice(-10) + " 00000 n \n";
    }
    add(table + "trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n" + xref + "\n%%EOF\n");
    return new Blob(chunks, { type: "application/pdf" });
  }

  document.querySelectorAll("figure[data-zoomable]").forEach(function (fig) {
    var board = fig.querySelector(".board");
    var svg = board.querySelector("svg");
    var label = fig.querySelector(".zl");
    var baseW = parseFloat(svg.getAttribute("data-base-width"));
    var baseH = parseFloat(svg.getAttribute("data-base-height"));
    var startW = baseW;
    var startH = baseH;
    var name = fig.getAttribute("data-name") || "graphique";
    var zoom = 1;

    function apply(value, px, py) {
      value = Math.max(STEPS[0], Math.min(STEPS[STEPS.length - 1], value));
      var oldZoom = zoom;
      var cx = (board.scrollLeft + px) / oldZoom;
      var cy = (board.scrollTop + py) / oldZoom;
      zoom = value;
      svg.setAttribute("width", Math.round(baseW * zoom));
      svg.setAttribute("height", Math.round(baseH * zoom));
      board.scrollLeft = cx * zoom - px;
      board.scrollTop = cy * zoom - py;
      label.textContent = Math.round(zoom * 100) + " %";
    }
    function step(direction, px, py) {
      var next = zoom;
      if (direction > 0) {
        for (var i = 0; i < STEPS.length; i++) { if (STEPS[i] > zoom + 0.001) { next = STEPS[i]; break; } }
      } else {
        for (var j = STEPS.length - 1; j >= 0; j--) { if (STEPS[j] < zoom - 0.001) { next = STEPS[j]; break; } }
      }
      apply(next, px === undefined ? board.clientWidth / 2 : px, py === undefined ? board.clientHeight / 2 : py);
    }
    function fit(floor) {
      var value = Math.min(1, (board.clientWidth - 2) / baseW);
      apply(Math.max(floor || 0, value), 0, 0);
      board.scrollLeft = 0; board.scrollTop = 0;
    }
    function on(key, handler) {
      var button = fig.querySelector('[data-x="' + key + '"]');
      if (button) button.addEventListener("click", handler);
    }
    function resize(w, h) {
      baseW = w; baseH = h;
      svg.setAttribute("viewBox", "0 0 " + w + " " + h);
      svg.setAttribute("data-base-width", w);
      svg.setAttribute("data-base-height", h);
      apply(zoom, board.clientWidth / 2, board.clientHeight / 2);
    }

    fig.querySelector('[data-z="in"]').addEventListener("click", function () { step(1); });
    fig.querySelector('[data-z="out"]').addEventListener("click", function () { step(-1); });
    fig.querySelector('[data-z="reset"]').addEventListener("click", function () { apply(1, 0, 0); });
    fig.querySelector('[data-z="fit"]').addEventListener("click", function () { fit(0); });
    board.addEventListener("wheel", function (event) {
      if (!event.ctrlKey && !event.metaKey) return;
      event.preventDefault();
      var box = board.getBoundingClientRect();
      step(event.deltaY < 0 ? 1 : -1, event.clientX - box.left, event.clientY - box.top);
    }, { passive: false });
    board.addEventListener("dblclick", function (event) {
      var box = board.getBoundingClientRect();
      step(event.ctrlKey ? -1 : 1, event.clientX - box.left, event.clientY - box.top);
    });
    var drag = null;
    board.addEventListener("pointerdown", function (event) {
      if (event.button !== 0) return;
      drag = { x: event.clientX, y: event.clientY, left: board.scrollLeft, top: board.scrollTop };
      board.classList.add("drag");
      board.setPointerCapture(event.pointerId);
    });
    board.addEventListener("pointermove", function (event) {
      if (!drag) return;
      board.scrollLeft = drag.left - (event.clientX - drag.x);
      board.scrollTop = drag.top - (event.clientY - drag.y);
    });
    function stop() { drag = null; board.classList.remove("drag"); }
    board.addEventListener("pointerup", stop);
    board.addEventListener("pointercancel", stop);

    /* Exports */
    on("svg", function () {
      download(new Blob([svgText(svg, baseW, baseH)], { type: "image/svg+xml;charset=utf-8" }), name + ".svg");
    });
    on("png", function () {
      raster(svgText(svg, baseW, baseH), baseW, baseH, 8000, function (canvas) {
        canvas.toBlob(function (blob) { download(blob, name + ".png"); }, "image/png");
      });
    });
    on("pdf", function () {
      raster(svgText(svg, baseW, baseH), baseW, baseH, 6000, function (canvas) {
        var data = atob(canvas.toDataURL("image/jpeg", 0.92).split(",")[1]);
        var bytes = new Uint8Array(data.length);
        for (var i = 0; i < data.length; i++) bytes[i] = data.charCodeAt(i);
        var factor = Math.min(1, 14000 / (0.75 * Math.max(baseW, baseH)));
        download(pdfBlob(bytes, canvas.width, canvas.height, baseW * 0.75 * factor, baseH * 0.75 * factor), name + ".pdf");
      });
    });
    on("mmd", function () {
      var source = fig.querySelector("textarea.mmd");
      if (source) download(new Blob([source.value], { type: "text/plain;charset=utf-8" }), name + ".mmd");
    });

    /* Déplacement des éléments des graphes de nœuds */
    var nodes = {};
    var edges = [];
    var content = svg.querySelector("g.content");
    var pristine = content ? content.cloneNode(true) : null;
    var legendHeight = 0;
    var vertical = false;

    function route(edge) {
      var a = nodes[edge.s], b = nodes[edge.t];
      if (!a || !b) return;
      var ax = a.cx + a.dx, ay = a.cy + a.dy, bx = b.cx + b.dx, by = b.cy + b.dy;
      var d, lx, ly, anchor;
      if (vertical) {
        if (!edge.back && by - b.h / 2 > ay + a.h / 2 + 12) {
          var v0 = ay + a.h / 2, v1 = by - b.h / 2, vm = (v0 + v1) / 2;
          d = "M" + ax + "," + v0 + " C" + ax + "," + vm + " " + bx + "," + vm + " " + bx + "," + v1;
          var s = 0.3, r = 1 - s;
          lx = (r * r * r + 3 * r * r * s) * ax + (3 * r * s * s + s * s * s) * bx + 3;
          ly = r * r * r * v0 + (3 * r * r * s + 3 * r * s * s) * vm + s * s * s * v1 - 5;
          anchor = "start";
        } else {
          var x0 = ax + a.w / 2, x1 = bx + b.w / 2;
          var lane = Math.max(x0, x1) + 34 + (edge.i % 4) * 10;
          d = "M" + x0 + "," + ay + " C" + lane + "," + ay + " " + lane + "," + by + " " + x1 + "," + by;
          lx = 0.75 * lane + 0.125 * (x0 + x1);
          ly = (ay + by) / 2 - 5;
          anchor = "middle";
        }
        edge.p.setAttribute("d", d);
        if (edge.label) {
          edge.label.setAttribute("x", lx);
          edge.label.setAttribute("y", ly);
          edge.label.setAttribute("text-anchor", anchor);
        }
        return;
      }
      if (!edge.back && bx - b.w / 2 > ax + a.w / 2 + 12) {
        var x0 = ax + a.w / 2, x1 = bx - b.w / 2, xm = (x0 + x1) / 2;
        d = "M" + x0 + "," + ay + " C" + xm + "," + ay + " " + xm + "," + by + " " + x1 + "," + by;
        var t = 0.3, u = 1 - t;
        lx = u * u * u * x0 + 3 * u * u * t * xm + 3 * u * t * t * xm + t * t * t * x1 + 3;
        ly = u * u * u * ay + 3 * u * u * t * ay + 3 * u * t * t * by + t * t * t * by - 5;
        anchor = "start";
      } else {
        var y0 = ay + a.h / 2, y1 = by + b.h / 2;
        var lane = Math.max(y0, y1) + 34 + (edge.i % 4) * 10;
        d = "M" + ax + "," + y0 + " C" + ax + "," + lane + " " + bx + "," + lane + " " + bx + "," + y1;
        lx = (ax + bx) / 2;
        ly = 0.75 * lane + 0.125 * (y0 + y1) - 5;
        anchor = "middle";
      }
      edge.p.setAttribute("d", d);
      if (edge.label) {
        edge.label.setAttribute("x", lx);
        edge.label.setAttribute("y", ly);
        edge.label.setAttribute("text-anchor", anchor);
      }
    }
    function grow() {
      var box = content.getBBox();
      var w = Math.max(startW, Math.ceil(box.x + box.width + MARGIN));
      var h = Math.max(startH, Math.ceil(legendHeight + box.y + box.height + MARGIN));
      if (w !== baseW || h !== baseH) resize(w, h);
    }
    function bind(node) {
      var g = node.g;
      g.addEventListener("dblclick", function (event) { event.stopPropagation(); });
      g.addEventListener("pointerdown", function (event) {
        if (event.button !== 0) return;
        event.stopPropagation();
        event.preventDefault();
        var from = { x: event.clientX, y: event.clientY, dx: node.dx, dy: node.dy };
        g.setPointerCapture(event.pointerId);
        g.classList.add("dragging");
        function move(e) {
          node.dx = from.dx + (e.clientX - from.x) / zoom;
          node.dy = from.dy + (e.clientY - from.y) / zoom;
          if (node.cx + node.dx - node.w / 2 < 8) node.dx = 8 - node.cx + node.w / 2;
          if (node.cy + node.dy - node.h / 2 < 8) node.dy = 8 - node.cy + node.h / 2;
          g.setAttribute("transform", "translate(" + node.dx + "," + node.dy + ")");
          edges.forEach(function (edge) { if (edge.s === node.id || edge.t === node.id) route(edge); });
        }
        function up(e) {
          g.removeEventListener("pointermove", move);
          g.removeEventListener("pointerup", up);
          g.removeEventListener("pointercancel", up);
          try { g.releasePointerCapture(e.pointerId); } catch (error) { /* déjà libéré */ }
          g.classList.remove("dragging");
          grow();
        }
        g.addEventListener("pointermove", move);
        g.addEventListener("pointerup", up);
        g.addEventListener("pointercancel", up);
      });
    }
    function collect() {
      nodes = {};
      edges = [];
      legendHeight = parseFloat(content.getAttribute("data-lh")) || 0;
      vertical = content.getAttribute("data-o") === "v";
      content.querySelectorAll("g.node").forEach(function (g) {
        var node = { id: g.getAttribute("data-id"), g: g, cx: +g.getAttribute("data-x"), cy: +g.getAttribute("data-y"),
                     w: +g.getAttribute("data-w"), h: +g.getAttribute("data-h"), dx: 0, dy: 0 };
        nodes[node.id] = node;
        bind(node);
      });
      content.querySelectorAll("path.edge").forEach(function (path) {
        var index = path.getAttribute("data-i");
        edges.push({ p: path, s: path.getAttribute("data-s"), t: path.getAttribute("data-t"),
                     back: path.getAttribute("data-k") === "1", i: +index,
                     label: content.querySelector('text[data-i="' + index + '"]') });
      });
    }
    if (fig.hasAttribute("data-drag") && content) {
      collect();
      on("layout", function () {
        var fresh = pristine.cloneNode(true);
        content.replaceWith(fresh);
        content = fresh;
        collect();
        resize(startW, startH);
      });
    }
    fig._fit = function () { fit(0.75); };
    fit(0.75);
  });

  /* Basculement entre la vue horizontale et la vue verticale d'un logigramme */
  document.querySelectorAll(".orient").forEach(function (wrap) {
    var button = wrap.querySelector('[data-orient="toggle"]');
    var horizontal = wrap.querySelector('[data-view="h"]');
    var vertical = wrap.querySelector('[data-view="v"]');
    button.addEventListener("click", function () {
      var toVertical = vertical.hidden;
      horizontal.hidden = toVertical;
      vertical.hidden = !toVertical;
      button.textContent = button.getAttribute(toVertical ? "data-to-horizontal" : "data-to-vertical");
      var shown = toVertical ? vertical : horizontal;
      var fig = shown.querySelector("figure[data-zoomable]");
      if (fig && fig._fit) fig._fit();
    });
  });
})();
"""
