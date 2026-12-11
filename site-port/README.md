# LaunchMetrics — versão de portfólio

Cópia do frontend do LaunchMetrics rodando **100% no navegador**, com dados
fictícios. Não conecta em backend, Supabase, Hotmart, Meta Ads, SendFlow,
Go High Level nem em nenhuma outra integração.

## O que tem aqui

Todas as telas e funções do dashboard original:

- **Lançamentos** — captação de leads por canal, CPL, ROAS, velocidade diária, UTMs
- **Lançamento Pago** — ingresso + carrinho por categoria, ajustes manuais, gráfico por dia
- **Perpétuos** — ofertas por categoria, aportes, impostos/taxas, ROAS por período
- **Dashboard de Vendas** — KPIs, receita por dia, ranking de produtos, vendas manuais, duplicadas
- **Placar de Líderes** — marcação de vendas por closer
- **Configurações** — usuários, placar, preços de ofertas

## Como os dados fictícios funcionam

- `src/mock/` gera ~150 dias de vendas com produtos genéricos (Produto 1…6),
  sempre relativos à data de hoje — a demo nunca "envelhece".
- `src/services/` tem a mesma interface do projeto original, mas lê/escreve
  nessa base em memória. As regras de negócio (venda efetiva, dedup por
  e-mail+oferta, recorrências, override de preço) são as mesmas do backend.
- Tudo que o visitante cadastrar/editar vale até recarregar a página.

## Rodar localmente

```bash
npm install
npm run dev      # http://localhost:5173
```

## Publicar no Netlify

- **Pelo site (arrastar e soltar):** rode `npm run build` e arraste a pasta `dist/`
  em https://app.netlify.com/drop
- **Pelo Git:** aponte o Netlify para esta pasta (`site-port` como *base directory*).
  O `netlify.toml` já define build (`npm run build`), pasta publicada (`dist`)
  e o redirect de SPA.

Não precisa de nenhuma variável de ambiente.
