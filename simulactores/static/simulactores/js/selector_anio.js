/*
 * Selector de año tipo rueda (como el del iPhone) para <input data-anio>.
 * El input original se queda en el formulario (oculto) y es el que se envía.
 * Opcional: data-anio-vacio="Todos" agrega una opción sin año.
 */
(function () {
  var ALTO = 36;          // alto de cada fila de la rueda
  var VISIBLES = 5;       // filas visibles (la del centro es la elegida)

  var ESTILOS = `
    .sa { position: relative; }
    .sa-campo { cursor: pointer; text-align: left; caret-color: transparent; }
    .sa-panel { position: absolute; z-index: 1050; top: calc(100% + 4px); left: 0; min-width: 100%; width: 150px;
      background: #fff; border: 1px solid #d5dee4; border-radius: 14px; padding: 6px;
      box-shadow: 0 10px 28px rgba(16, 24, 32, .16); }
    .sa-rueda { position: relative; height: ${ALTO * VISIBLES}px; overflow-y: scroll; scroll-snap-type: y mandatory;
      scrollbar-width: none; perspective: 420px; cursor: grab; user-select: none;
      -webkit-mask-image: linear-gradient(transparent, #000 30%, #000 70%, transparent);
              mask-image: linear-gradient(transparent, #000 30%, #000 70%, transparent); }
    .sa-rueda::-webkit-scrollbar { display: none; }
    .sa-rueda.arrastrando { cursor: grabbing; scroll-snap-type: none; }
    .sa-rueda ul { list-style: none; margin: 0; padding: ${ALTO * 2}px 0; }
    .sa-rueda li { height: ${ALTO}px; line-height: ${ALTO}px; text-align: center; scroll-snap-align: center;
      font-size: 1.05rem; transform-origin: center; transition: color .1s; }
    .sa-rueda li.centro { font-weight: 700; color: #79242f; }
    .sa-banda { position: absolute; left: 6px; right: 6px; top: ${6 + ALTO * 2}px; height: ${ALTO}px;
      border-radius: 10px; background: rgba(121, 36, 47, .08); pointer-events: none; }
    .sa-listo { display: block; width: 100%; margin-top: 6px; border: 0; border-radius: 10px; padding: 6px;
      background: #79242f; color: #fff; font-weight: 600; }
    html[data-tema="oscuro"] .sa-panel { background: #182027; border-color: #34424c; box-shadow: 0 10px 28px rgba(0,0,0,.45); }
    html[data-tema="oscuro"] .sa-rueda li { color: #e7ebee; }
    html[data-tema="oscuro"] .sa-rueda li.centro { color: #f0c1c8; }
    html[data-tema="oscuro"] .sa-banda { background: rgba(240, 193, 200, .10); }
  `;

  function preparar(original) {
    var actual = new Date().getFullYear();
    var min = parseInt(original.dataset.anioMin || original.min || 2020, 10);
    var max = parseInt(original.dataset.anioMax || original.max || actual + 1, 10);
    if (max > actual + 1) max = actual + 1;
    var valorInicial = parseInt(original.value, 10);
    if (valorInicial) { min = Math.min(min, valorInicial); max = Math.max(max, valorInicial); }
    var textoVacio = original.dataset.anioVacio;

    var opciones = [];
    if (textoVacio !== undefined) opciones.push({ valor: '', texto: textoVacio || 'Todos' });
    for (var a = min; a <= max; a++) opciones.push({ valor: String(a), texto: String(a) });

    var wrapper = document.createElement('div');
    wrapper.className = 'sa';
    var campo = document.createElement('input');
    campo.type = 'text';
    campo.readOnly = true;
    campo.className = (original.className || 'form-control') + ' sa-campo';
    campo.setAttribute('role', 'combobox');
    campo.setAttribute('aria-expanded', 'false');
    if (original.getAttribute('style')) campo.setAttribute('style', original.getAttribute('style'));
    campo.placeholder = textoVacio !== undefined ? (textoVacio || 'Todos') : 'Año';

    var panel = document.createElement('div');
    panel.className = 'sa-panel';
    panel.hidden = true;
    panel.innerHTML = '<div class="sa-banda"></div><div class="sa-rueda" tabindex="-1"><ul></ul></div>' +
                      '<button type="button" class="sa-listo">Listo</button>';
    var rueda = panel.querySelector('.sa-rueda');
    var ul = rueda.querySelector('ul');
    opciones.forEach(function (op, i) {
      var li = document.createElement('li');
      li.textContent = op.texto;
      li.addEventListener('click', function () { irA(i, true); });
      ul.appendChild(li);
    });
    var items = ul.children;

    original.parentNode.insertBefore(wrapper, original);
    wrapper.appendChild(campo);
    wrapper.appendChild(panel);
    wrapper.appendChild(original);
    original.type = 'hidden';

    if (original.id) {
      campo.id = original.id + '-rueda';
      var etiqueta = document.querySelector('label[for="' + original.id + '"]');
      if (etiqueta) etiqueta.htmlFor = campo.id;
    }

    function indiceDeValor() {
      var i = opciones.findIndex(function (op) { return op.valor === String(original.value || ''); });
      return i === -1 ? opciones.findIndex(function (op) { return op.valor === String(actual); }) : i;
    }

    function mostrar() {
      var op = opciones.find(function (o) { return o.valor === String(original.value || ''); });
      campo.value = op && op.valor ? op.texto : (original.value || '');
    }

    // Efecto de rueda: cada fila gira según su distancia al centro.
    function curvar() {
      var centro = rueda.scrollTop / ALTO;
      for (var i = 0; i < items.length; i++) {
        var d = i - centro;
        var angulo = Math.max(-80, Math.min(80, d * 22));
        items[i].style.transform = 'rotateX(' + (-angulo) + 'deg)';
        items[i].style.opacity = Math.max(0.25, 1 - Math.abs(d) * 0.28);
        items[i].classList.toggle('centro', Math.round(centro) === i);
      }
    }

    function elegirCentro() {
      var i = Math.max(0, Math.min(opciones.length - 1, Math.round(rueda.scrollTop / ALTO)));
      if (String(original.value || '') !== opciones[i].valor) {
        original.value = opciones[i].valor;
        original.dispatchEvent(new Event('change', { bubbles: true }));
      }
      mostrar();
    }

    function irA(i, suave) {
      rueda.scrollTo({ top: i * ALTO, behavior: suave ? 'smooth' : 'auto' });
    }

    var espera;
    rueda.addEventListener('scroll', function () {
      curvar();
      clearTimeout(espera);
      espera = setTimeout(elegirCentro, 120);
    });

    // Arrastrar con el mouse (en el celular el dedo ya desplaza la rueda).
    var arrastre = null;
    rueda.addEventListener('pointerdown', function (e) {
      if (e.pointerType !== 'mouse') return;
      arrastre = { y: e.clientY, top: rueda.scrollTop, movio: false };
      rueda.setPointerCapture(e.pointerId);
    });
    rueda.addEventListener('pointermove', function (e) {
      if (!arrastre) return;
      var dy = e.clientY - arrastre.y;
      if (Math.abs(dy) > 3) { arrastre.movio = true; rueda.classList.add('arrastrando'); }
      rueda.scrollTop = arrastre.top - dy;
    });
    function soltar() {
      if (!arrastre) return;
      var movio = arrastre.movio;
      arrastre = null;
      rueda.classList.remove('arrastrando');
      if (movio) irA(Math.round(rueda.scrollTop / ALTO), true);
    }
    rueda.addEventListener('pointerup', soltar);
    rueda.addEventListener('pointercancel', soltar);

    // La tarjeta que contiene el campo se pone por encima mientras la rueda está abierta.
    var tarjeta = wrapper;
    while (tarjeta.parentElement && !/^(MAIN|BODY)$/.test(tarjeta.parentElement.tagName)) {
      tarjeta = tarjeta.parentElement;
    }

    function abrir() {
      if (!panel.hidden) return;
      if (getComputedStyle(tarjeta).position === 'static') tarjeta.style.position = 'relative';
      tarjeta.style.zIndex = 30;
      tarjeta.style.overflow = 'visible';
      panel.hidden = false;
      campo.setAttribute('aria-expanded', 'true');
      irA(indiceDeValor(), false);
      curvar();
      setTimeout(function () { document.addEventListener('pointerdown', fuera); }, 0);
    }

    function cerrar() {
      if (panel.hidden) return;
      elegirCentro();
      panel.hidden = true;
      tarjeta.style.zIndex = '';
      tarjeta.style.overflow = '';
      campo.setAttribute('aria-expanded', 'false');
      document.removeEventListener('pointerdown', fuera);
    }

    function fuera(e) {
      if (!wrapper.contains(e.target)) cerrar();
    }

    campo.addEventListener('click', function () { panel.hidden ? abrir() : cerrar(); });
    panel.querySelector('.sa-listo').addEventListener('click', function () { cerrar(); campo.focus(); });
    campo.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        abrir();
        var i = Math.round(rueda.scrollTop / ALTO) + (e.key === 'ArrowDown' ? 1 : -1);
        irA(Math.max(0, Math.min(opciones.length - 1, i)), true);
      } else if (e.key === 'Enter' || e.key === ' ') {
        e.preventDefault();
        panel.hidden ? abrir() : cerrar();
      } else if (e.key === 'Escape' || e.key === 'Tab') {
        cerrar();
      }
    });

    mostrar();
  }

  function iniciar() {
    var estilo = document.createElement('style');
    estilo.textContent = ESTILOS;
    document.head.appendChild(estilo);
    document.querySelectorAll('input[data-anio]').forEach(preparar);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar);
  } else {
    iniciar();
  }
})();
