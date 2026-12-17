/**
 * A marca, num lugar só.
 *
 * Nome, subtítulo e título da aba saem daqui para a interface inteira — a
 * próxima troca de nome é neste arquivo. Dois lugares não importam TypeScript e
 * repetem o texto à mão: o `<title>` e a `description` do `index.html` (precisam
 * existir antes de o JavaScript carregar) e o desenho de `public/favicon.svg`.
 * O `brand.test.ts` compara o `index.html` com este arquivo, então esquecer um
 * deles quebra o teste em vez de passar calado.
 *
 * O subtítulo fica em inglês porque é parte do nome do produto; o resto da
 * interface continua em português.
 *
 * O que NÃO é marca e não muda junto: variáveis `FLYHUB_*`, cookie e chaves de
 * storage, unidades systemd, projeto/containers do Compose, banco, caminhos e
 * o produto da DJI (FlightHub). São identificadores técnicos — renomeá-los
 * desloga todo mundo ou quebra o deploy, e ninguém os vê na tela.
 */
const name = "BeltSentinel";
const tagline = "AI Belt Guard Inspection";

export const BRAND = {
  name,
  tagline,
  /** Título da aba do navegador. Repetido no `index.html`. */
  title: `${name} — ${tagline}`,
  /** O que o produto faz, em uma linha. Repetido na meta description. */
  description: "Inspeção por drone e IA das grades de proteção de correias transportadoras.",
} as const;
