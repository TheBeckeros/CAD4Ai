// CAD4Ai viewer part 18-dash: the dashboard beside SolidCraft (viewer.html?dash=1).
// Classic script (shares the global scope with the other parts); see appjs/README.md.
'use strict';
// The same page without the 3D view: SolidCraft draws the model, this narrow window keeps the parts, parameters,
// versions, notes, checks and computations. DASH (01-core) switches off the renderer and the mesh; here the page is
// rearranged into one column with the icon rail, and what only makes sense over a drawn model is hidden (viewer.html,
// body.dash).
/** A model without a list of its parts (an STL): say so and offer the 3D page. */
function dashNoList(path) {
  disposeModel();
  model.info = model.bbox = null;   // nothing is shown now: the previous model must load again when it comes back
  renderParts(); renderTabs();
  $('title').innerHTML = $('src').textContent = '';
  $('loading').classList.remove('on');
  $('overlay').innerHTML = `<div>${esc(path.split(/[\\/]/).pop())} has no list of parts.<br><a href="/" target="_blank">Open it in the 3D preview</a></div>`;
  $('overlay').style.display = '';
}
if (DASH) {
  document.body.classList.add('dash');
  document.title = 'CAD4Ai dashboard';
  labelRenderer.domElement.remove();
  // the parts panel is the first tab of the rail
  const tab = $('tab-parts');
  tab.classList.add('tab');
  $('tabbody').prepend(tab);
  const b = document.createElement('button');
  b.dataset.tab = 'parts'; b.title = 'Parts';
  b.innerHTML = '<svg viewBox="0 0 16 16"><path d="M8 1.5l6 3.2v6.6L8 14.5l-6-3.2V4.7z"/><path d="M2 4.7l6 3.3 6-3.3M8 8v6.5"/></svg>Parts';
  $('tabs').prepend(b);
  for (const t of document.querySelectorAll('#tabs button')) t.onclick = () => { openTab(t.dataset.tab); fitPartRows(); };
  $('side').classList.remove('hidden', 'rail');
  new ResizeObserver(() => fitPartRows()).observe($('tabbody'));
  // the mass of the model goes with its parts, the surface analysis around it is SolidCraft's
  const mat = $('massMat').closest('.row');
  tab.append(mat.previousElementSibling, mat, $('massOut'));
  $('overlay').innerHTML = 'Waiting for a model…';
  // messages and the spinner over the whole window, not over the missing view
  $('app').append($('toast'), $('loading'));
  const home = document.querySelector('.pages a[href="/"]');
  home.title = 'Parts, parameters, versions and notes of the model';
  home.addEventListener('click', e => e.preventDefault());
  home.insertAdjacentHTML('afterend', '<a href="/" target="_blank" class="full" title="Open the 3D preview in a new window"><svg viewBox="0 0 16 16"><path d="M6.5 2.5h-4v11h11v-4"/><path d="M9.5 2.5h4v4M13.5 2.5L7.500 8.500"/></svg></a>');
  for (const a of document.querySelectorAll('.pages a[href="/canvas"]')) a.target = '_blank';
  $('mShot').nextElementSibling.nextElementSibling.textContent = 'Claude gets your text with the model, its script and parameters.';
  setXMode('dis');
  openTab('parts');
}
