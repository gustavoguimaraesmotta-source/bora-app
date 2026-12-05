# Bora (nome provisório)

👉 **Use online:** https://gustavoguimaraesmotta-source.github.io/bora-app/

App de mapa pra descobrir onde comer e beber, guiado pelo que está **viralizando** nas redes (TikTok, Instagram, YouTube) e na internet.

> Problema: a gente descobre lugar no TikTok/Instagram, mas na hora de decidir abre o Google Maps, que não tem nada disso, e acaba indo "no mesmo de sempre".

## O que tem no protótipo (`index.html`)
Abre o arquivo no navegador, não precisa instalar nada.

- **Mapa** com pins. O número no pin é o **índice de hype** (0 a 100). Os que estão acima de 85 pulsam.
- **Filtros**: tipo de comida/lugar, faixa de preço, aberto agora, só viralizando.
- **Ranking**: "Subindo agora", "Mais falados" e "Valeu o hype".
- **Busca** por nome, prato, bairro ou vibe ("smash", "drinks", "pet friendly").
- **Salvos**: lista de "quero ir" (fica salva no navegador).
- **Ficha do lugar**: preço, gasto médio, horário, vibe, cardápio com preços, gráfico de tendência e **de onde veio o hype** (Instagram, YouTube, matérias, avaliações novas no Google).
- **Decide pra mim**: sorteia um lugar entre os filtrados, priorizando o que está aberto e em alta.

Os lugares e números são **fictícios** (mapa ilustrativo de BH). Servem só pra ver a experiência.

## Como o hype vai funcionar de verdade (o "robô")
Roda sozinho todo dia:

1. **Coleta**
   - Instagram: API oficial (Graph API, conta business), busca por hashtags (#hamburguerbh, #ondecomerbh...). Tem limite de hashtags por semana.
   - YouTube/Shorts: API oficial de busca.
   - Internet: busca automática em matérias, blogs e listas ("novos restaurantes BH").
   - Google Maps (Places API): velocidade de avaliações novas.
   - Google Trends: crescimento de buscas pelo nome do lugar.
   - TikTok: a API oficial não permite buscar vídeos de terceiros pra uso comercial. Opção: fornecedores de dados (Apify, EnsembleData), que são zona cinzenta nos termos de uso. Usar só números, sem republicar vídeo.
2. **Identificar o lugar**: uma IA lê legenda, hashtags, localização e texto, e casa com um lugar do Google Places.
3. **Índice de hype**: crescimento em 7 dias (pesa mais), número de criadores/fontes diferentes, recência (decai com o tempo), sinais do Google, comportamento no app.
4. **Complemento manual**: usuários colam links de vídeos; isso reforça o índice.

> Antes de construir: confirmar os limites atuais de cada API (TikTok e Meta mudam as regras com frequência).

## Próximos passos
1. [ ] Validar o protótipo com amigos (o que falta? o que sobra?)
2. [ ] Escolher nome definitivo
3. [ ] Definir stack: sugestão **React Native (Expo)** pro app + **Supabase** (banco, login) + **Mapbox ou Google Maps**
4. [ ] Puxar lugares reais de uma cidade (Google Places API) pra 3 categorias: hambúrguer, bar, café
5. [ ] Primeira versão do robô: Instagram hashtags + avaliações do Google + IA pra identificar o lugar
6. [ ] Fórmula do índice de hype v1
7. [ ] Votação em grupo (link pros amigos darem like/dislike entre opções)

## Ideias guardadas pra depois
- Votação em grupo estilo Tinder
- Selo "Viral e vale a pena" vs "Só hype"
- Fila/lotação agora (informada pelos usuários)
- Rotas de rolê (jantar + drink perto)
- Monetização: destaque pago, estatísticas pro restaurante, cupons
