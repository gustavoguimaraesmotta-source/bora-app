# Como ligar as partes que precisam de conta

Tudo grátis e **sem cartão de crédito**. Cada parte é independente: dá pra ligar uma de cada vez.
As chaves vão em **GitHub > repositório bora-app > Settings > Secrets and variables > Actions > New repository secret**.
Depois de configurar, rode o robô em **Actions > Robô de hype > Run workflow** (ou espere a rodada diária das 7h).

---

## 1. Supabase: avaliações, links do TikTok e votação em grupo ✅ feito
1. Crie uma conta em https://supabase.com (pode entrar com o GitHub) e clique em **New project**. Região: São Paulo.
2. No projeto, abra **SQL Editor > New query**, cole todo o conteúdo de `supabase/schema.sql` e clique em **Run**.
3. Em **Project Settings > API** (ou **Data API**), copie a **Project URL** e a chave **anon public**.
4. Coloque as duas no arquivo `config.js` (é seguro: essa chave é feita pra ficar no navegador).
5. Pronto: o robô lê a URL e a chave pública direto do `config.js`, não precisa criar secrets.

> Atenção: no plano grátis, o projeto Supabase pausa depois de 7 dias sem nenhum acesso. É só entrar no painel e reativar.

## 2. Gemini: IA que descobre de qual lugar o post fala ✅ feito
1. Entre em https://aistudio.google.com com sua conta Google e clique em **Get API key > Create API key**.
2. Crie o secret `GEMINI_KEY` com essa chave.

> O Gemini Plus (do app) não dá acesso à API; essa chave é do plano grátis da API, que é separado e não pede cartão.

## 3. YouTube: vídeos e Shorts sobre lugares de BH ✅ feito
1. Em https://console.cloud.google.com crie um projeto (não precisa ativar faturamento).
2. **APIs e serviços > Biblioteca**: ative a **YouTube Data API v3**.
3. **Credenciais > Criar credenciais > Chave de API**.
4. Crie o secret `YT_KEY`.

## 4. Instagram: hashtags, criadores e fotos dos lugares (o principal) ✅ feito (06/12/2026: conta @boraa.bh, página Bora BH, app Bora BH Robo; token vence ~04/02/2027)
Precisa de: uma conta Instagram **profissional** (Criador ou Empresa) ligada a uma **Página do Facebook**.
1. No Instagram: Configurações > Tipo de conta > mudar para conta profissional. Ligue a uma Página do Facebook (pode criar uma página "Bora BH").
2. Em https://developers.facebook.com crie um app (tipo **Business**).
3. Adicione o produto **Instagram Graph API** (ou "Instagram" com login do Facebook).
4. No **Graph API Explorer**, gere um token com as permissões `instagram_basic`, `pages_show_list`, `pages_read_engagement` e `instagram_manage_insights`.
5. Troque por um **token de longa duração** (60 dias) e pegue o **ID da conta Instagram** (`GET /me/accounts` > página > `instagram_business_account`).
6. Crie os secrets `IG_TOKEN` e `IG_USER_ID`.
7. Em `robo/config.json`, coloque em `instagram_criadores` os @ dos perfis de comida de BH que você segue (só contas profissionais funcionam).

> O token dura 60 dias: precisa renovar. A busca por hashtag tem limite de 30 hashtags diferentes por semana por conta.

---

## Como saber se está funcionando
- **Actions > Robô de hype**: o log mostra quantos posts vieram de cada fonte e quantos lugares ganharam hype.
- No app, os pins com número aparecem no mapa e o Ranking se enche.
