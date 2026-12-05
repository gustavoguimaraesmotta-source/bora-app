# Bora (nome provisório)

👉 **Use online:** https://gustavoguimaraesmotta-source.github.io/bora-app/

App de mapa pra descobrir onde comer e beber em BH, guiado pelo que está **viralizando** nas redes. Instalável no celular (PWA). **100% grátis**, sem nenhum serviço pago.

> Problema: a gente descobre lugar no TikTok/Instagram, mas na hora de decidir abre o Google Maps, que não tem nada disso, e acaba indo "no mesmo de sempre".

## O que o app faz
- **Mapa** com os restaurantes, bares e cafés reais de BH (≈5 mil lugares). O número no pin é o **índice de hype**.
- **Filtros** por tipo (hambúrguer, bar, japonês, pizza, mexicano, café, brunch, doces), faixa de preço e "viralizando".
- **Ranking**: subindo agora, mais falados, valeu o hype.
- **Busca** por nome, rua ou tipo, e **perto de mim**.
- **Ficha do lugar**: endereço, Instagram, site, telefone, hype e de onde ele vem, fotos do Instagram do lugar, preço, gasto e fila.
- **A galera contribui**: conta se valeu o hype, informa preço, gasto e fila, e manda vídeos do TikTok/Reels.
- **Decide pra mim**: sorteia entre os lugares visíveis no mapa, priorizando os em alta.
- **Votação em grupo**: salva alguns lugares, gera um link, os amigos votam.

## Como funciona (tudo grátis)
| Parte | Serviço | Onde |
|---|---|---|
| App | GitHub Pages | `index.html`, `app.js` |
| Mapa | OpenStreetMap | |
| Lugares | Overture Maps (base aberta) | `robo/importar_lugares.py`, todo mês |
| Hype | Instagram Graph API, YouTube Data API, links do TikTok | `robo/robo_hype.py`, todo dia |
| IA (achar o lugar no post) | API do Gemini, plano grátis | dentro do robô |
| Avaliações, links e votação | Supabase, plano grátis | `supabase/schema.sql`, `config.js` |
| Robôs | GitHub Actions | `.github/workflows/` |

**Pra ligar as partes que precisam de conta (Supabase, Gemini, YouTube, Instagram), siga o [SETUP.md](SETUP.md).**

### O índice de hype
Para cada lugar, o robô junta as menções dos últimos 7 dias. Cada post vale mais quanto mais curtidas e comentários tiver, e o lugar ganha bônus quando vários perfis diferentes falam dele. O resultado vira uma nota de 0 a 100, e a variação é a diferença em relação à semana anterior.

## Testar no computador
```powershell
powershell -ExecutionPolicy Bypass -File serve.ps1
```
Depois, abra http://localhost:5180

## Próximos passos
> Observação (05/12/2026): o ranking de hype mostra só uns 3 lugares, porque por enquanto só o YouTube alimenta o robô. Isso é pouco: o hype precisa de mais fontes.

- [x] Supabase, Gemini e YouTube ligados
- [x] Franquias, redes grandes e fast food fora do mapa
- [ ] **Instagram (o principal):** conta profissional + página do Facebook + app da Meta, secrets `IG_TOKEN` e `IG_USER_ID` (SETUP.md, passo 4)
- [ ] **Lista de criadores de comida de BH** em `robo/config.json` (`instagram_criadores`): os @ que mais postam lugares de BH
- [ ] Mais buscas do YouTube em `robo/config.json` (por bairro e tipo de comida)
- [ ] Puxar a galera pra mandar links do TikTok/Reels pelo app (cada link conta pro hype)
- [ ] Montar a lista de criadores de comida de BH em `robo/config.json`
- [ ] Validar com amigos
- [ ] Escolher o nome definitivo
- [ ] Horário de funcionamento (a base aberta quase não tem: vir da galera ou da bio do Instagram)
- [ ] Revisar categorias (ex.: "Doces" inclui lojas de doces e sorveterias)
