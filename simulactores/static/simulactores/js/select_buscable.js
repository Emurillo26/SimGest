/*
 * Convierte un <select data-buscable="Buscar actor…"> en un campo donde se
 * escribe para filtrar las opciones. El <select> original se queda oculto en
 * el formulario y es el que se envía.
 */
(function () {
  var ESTILOS = `
    .sb { position: relative; }
    .sb-lista { position: absolute; z-index: 1050; left: 0; right: 0; top: calc(100% + 4px);
      max-height: 260px; overflow-y: auto; margin: 0; padding: 4px; list-style: none;
      background: #fff; border: 1px solid #d5dee4; border-radius: 12px;
      box-shadow: 0 10px 28px rgba(16, 24, 32, .14); }
    .sb-lista li { padding: 7px 10px; border-radius: 8px; cursor: pointer; }
    .sb-lista li.activo, .sb-lista li:hover { background: #eaf1f6; }
    .sb-lista li.elegido { font-weight: 600; }
    .sb-lista li.vacio { color: #6c7a84; cursor: default; background: none; }
    html[data-tema="oscuro"] .sb-lista { background: #182027; border-color: #34424c;
      box-shadow: 0 10px 28px rgba(0, 0, 0, .45); }
    html[data-tema="oscuro"] .sb-lista li.activo,
    html[data-tema="oscuro"] .sb-lista li:hover { background: #24343d; }
    html[data-tema="oscuro"] .sb-lista li.vacio { color: #9fb0b9; }
  `;

  function normalizar(texto) {
    return texto.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();
  }

  function preparar(select) {
    var wrapper = document.createElement('div');
    wrapper.className = 'sb';
    var input = document.createElement('input');
    input.type = 'text';
    input.className = 'form-control';
    input.autocomplete = 'off';
    input.placeholder = select.dataset.buscable || (select.options[0] && !select.options[0].value ? select.options[0].text : '');
    input.setAttribute('role', 'combobox');
    input.setAttribute('aria-expanded', 'false');
    var lista = document.createElement('ul');
    lista.className = 'sb-lista';
    lista.setAttribute('role', 'listbox');
    lista.hidden = true;

    select.parentNode.insertBefore(wrapper, select);
    wrapper.appendChild(input);
    wrapper.appendChild(lista);
    wrapper.appendChild(select);
    select.hidden = true;
    select.tabIndex = -1;

    if (select.id) {
      input.id = select.id + '-buscar';
      var etiqueta = document.querySelector('label[for="' + select.id + '"]');
      if (etiqueta) etiqueta.htmlFor = input.id;
    }

    var opciones = Array.prototype.map.call(select.options, function (o) {
      return { valor: o.value, texto: o.text, clave: normalizar(o.text) };
    });
    var visibles = [];
    var activo = -1;

    function textoElegido() {
      var o = select.options[select.selectedIndex];
      return o && o.value ? o.text : '';
    }

    function pintar() {
      lista.innerHTML = '';
      visibles.forEach(agregar);
      if (!visibles.some(function (op) { return op.valor; })) {
        var vacio = document.createElement('li');
        vacio.className = 'vacio';
        vacio.textContent = 'Sin coincidencias';
        lista.appendChild(vacio);
      }
      var actual = lista.children[activo];
      if (actual) actual.scrollIntoView({ block: 'nearest' });
    }

    function agregar(op, i) {
      var li = document.createElement('li');
      li.textContent = op.texto;
      li.setAttribute('role', 'option');
      if (i === activo) li.className = 'activo';
      if (op.valor === select.value) li.className += ' elegido';
      li.addEventListener('mousedown', function (e) {
        e.preventDefault();
        elegir(op);
      });
      lista.appendChild(li);
    }

    function filtrar() {
      var q = normalizar(input.value);
      var elegido = textoElegido();
      // Si el texto es el de la opción ya elegida, se muestran todas.
      if (elegido && input.value === elegido) q = '';
      visibles = opciones.filter(function (op) {
        if (!op.valor) return !select.required;   // «Todos» siempre a mano
        return !q || op.clave.indexOf(q) !== -1;
      });
      var conValor = visibles.findIndex(function (op) { return op.valor; });
      activo = q && conValor !== -1 ? conValor : (visibles.length ? 0 : -1);
      pintar();
    }

    // La tarjeta que contiene el filtro se pone por encima de las de abajo mientras la lista está abierta.
    var tarjeta = wrapper;
    while (tarjeta.parentElement && !/^(MAIN|BODY)$/.test(tarjeta.parentElement.tagName)) {
      tarjeta = tarjeta.parentElement;
    }

    function abrir() {
      if (getComputedStyle(tarjeta).position === 'static') tarjeta.style.position = 'relative';
      tarjeta.style.zIndex = 30;
      tarjeta.style.overflow = 'visible';
      lista.hidden = false;
      input.setAttribute('aria-expanded', 'true');
      filtrar();
    }

    function cerrar() {
      // Si escribió parte de un nombre y no eligió de la lista, se toma la primera coincidencia
      // (antes el filtro se enviaba sin actor y «no encontraba» a nadie).
      var q = normalizar(input.value);
      if (q && input.value !== textoElegido()) {
        var coincidencia = opciones.filter(function (op) { return op.valor && op.clave.indexOf(q) !== -1; })[0];
        if (coincidencia && coincidencia.valor !== select.value) {
          select.value = coincidencia.valor;
          select.dispatchEvent(new Event('change', { bubbles: true }));
        }
      }
      // Si borró el texto, vuelve a la opción vacía («Todos»).
      if (!input.value.trim() && select.value && !select.required) {
        select.value = '';
        select.dispatchEvent(new Event('change', { bubbles: true }));
      }
      lista.hidden = true;
      tarjeta.style.zIndex = '';
      tarjeta.style.overflow = '';
      input.setAttribute('aria-expanded', 'false');
      input.value = textoElegido();
    }

    function elegir(op) {
      select.value = op.valor;
      input.value = op.valor ? op.texto : '';
      select.dispatchEvent(new Event('change', { bubbles: true }));
      cerrar();
    }

    input.value = textoElegido();
    input.addEventListener('focus', function () { input.select(); abrir(); });
    input.addEventListener('click', abrir);
    input.addEventListener('input', function () { lista.hidden = false; filtrar(); });
    input.addEventListener('blur', cerrar);
    input.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        e.preventDefault();
        if (lista.hidden) return abrir();
        if (!visibles.length) return;
        activo = (activo + (e.key === 'ArrowDown' ? 1 : -1) + visibles.length) % visibles.length;
        pintar();
      } else if (e.key === 'Enter') {
        if (!lista.hidden && visibles[activo]) {
          e.preventDefault();
          elegir(visibles[activo]);
        }
      } else if (e.key === 'Escape') {
        cerrar();
      }
    });
  }

  function iniciar() {
    var estilo = document.createElement('style');
    estilo.textContent = ESTILOS;
    document.head.appendChild(estilo);
    document.querySelectorAll('select[data-buscable]').forEach(preparar);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar);
  } else {
    iniciar();
  }
})();
