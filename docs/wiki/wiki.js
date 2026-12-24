// Each translation has its own static URL. Matching section IDs let readers
// switch languages from a shared link without losing their place.
const languageLink = document.getElementById('language');
const alternate = languageLink.href;
const requested = new URLSearchParams(location.search).get('lang');
function linkSection() {
  languageLink.href = alternate + location.hash;
}
linkSection();
window.addEventListener('hashchange', linkSection);
if (requested === languageLink.lang.split('-')[0]) {
  location.replace(languageLink.href);
}

// Leave the long table of contents one tap away on a phone.
const contents = document.querySelector('aside details');
const compact = matchMedia('(max-width: 840px)');
contents.open = !compact.matches;
compact.addEventListener('change', () => { contents.open = !compact.matches; });
