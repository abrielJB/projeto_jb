// Filtros que atualizam sozinhos
document.querySelectorAll('[data-auto]').forEach(e => e.addEventListener('change', () => e.form.submit()));

// Mostrar ou ocultar números no painel
const botao = document.getElementById('ver-numeros');
if (botao) {
  const rotulo = () => { botao.textContent = document.body.classList.contains('num') ? 'Ocultar números' : 'Mostrar números'; };
  botao.addEventListener('click', () => { document.body.classList.toggle('num'); rotulo(); });
  rotulo();
}

// Dica com os números: aparece na hora e continua certa quando a página rola
const dica = document.createElement('div');
dica.id = 'dica'; dica.hidden = true; document.body.append(dica);
let pos = null;
function mostrar(x, y, alvo) {
  pos = [x, y];
  const a = alvo?.closest?.('[data-dica]');
  dica.hidden = !a;
  if (!a) return;
  dica.textContent = a.dataset.dica;
  const w = dica.offsetWidth, h = dica.offsetHeight;
  dica.style.left = Math.max(8, Math.min(x + 16, innerWidth - w - 8)) + 'px';
  dica.style.top = (y + 18 + h > innerHeight ? Math.max(8, y - h - 12) : y + 18) + 'px';
}
for (const ev of ['pointermove', 'pointerdown']) document.addEventListener(ev, e => mostrar(e.clientX, e.clientY, e.target));
document.addEventListener('scroll', () => pos && mostrar(...pos, document.elementFromPoint(...pos)), true);
document.documentElement.addEventListener('pointerleave', () => { dica.hidden = true; pos = null; });

// Arrastar no quadro: envia o mesmo formulário que o botão da ficha usaria
const formulario = document.getElementById('mover');
if (formulario) {
  let ficha = null;
  document.querySelectorAll('.ficha').forEach(f => {
    f.addEventListener('dragstart', e => { ficha = f; e.dataTransfer.effectAllowed = 'move'; dica.hidden = true; });
    f.addEventListener('dragend', () => { ficha = null; });
  });
  document.querySelectorAll('.coluna').forEach(c => {
    c.addEventListener('dragover', e => { if (ficha) { e.preventDefault(); c.classList.add('alvo'); } });
    c.addEventListener('dragleave', e => { if (!c.contains(e.relatedTarget)) c.classList.remove('alvo'); });
    c.addEventListener('drop', e => {
      e.preventDefault(); c.classList.remove('alvo');
      if (!ficha || ficha.closest('.coluna') === c) return;
      formulario.action = ficha.dataset.mover;
      formulario.elements.etapa.value = c.dataset.etapa;
      formulario.submit();
    });
  });
}

// Confirmação de ações sem volta
document.querySelectorAll('[data-confirma]').forEach(f => f.addEventListener('submit', e => { if (!confirm(f.dataset.confirma)) e.preventDefault(); }));

// Menu recolhido: lembrado por cookie para a página já chegar no formato certo
document.getElementById('recolher')?.addEventListener('click', () => {
  const fechado = document.body.classList.toggle('recolhido');
  document.cookie = `menu=${fechado ? 'recolhido' : 'aberto'};path=/;max-age=31536000;samesite=lax`;
});
