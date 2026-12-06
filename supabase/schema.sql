-- Banco do Bora no Supabase (plano grátis).
-- Como usar: Supabase > SQL Editor > New query > cole tudo isto > Run.

-- Links de vídeos (TikTok/Reels) que os usuários mandam sobre um lugar
create table if not exists links (
  id bigint generated always as identity primary key,
  place_k int not null,
  url text not null check (url ~* '^https://(www\.|vm\.|vt\.)?(tiktok\.com|instagram\.com)/'),
  created_at timestamptz not null default now()
);

-- O que as pessoas contam depois de ir: preço, gasto, se valeu o hype, fila
create table if not exists avaliacoes (
  id bigint generated always as identity primary key,
  place_k int not null,
  preco smallint check (preco between 1 and 4),
  gasto int check (gasto between 1 and 2000),
  valeu boolean,
  fila smallint check (fila between 0 and 180),
  created_at timestamptz not null default now()
);

-- Votação em grupo ("onde a gente vai?")
create table if not exists grupos (
  id uuid primary key default gen_random_uuid(),
  opcoes int[] not null check (cardinality(opcoes) between 2 and 8),
  created_at timestamptz not null default now()
);
create table if not exists votos (
  id bigint generated always as identity primary key,
  grupo uuid not null references grupos(id) on delete cascade,
  quem text not null check (char_length(quem) between 1 and 40),
  place_k int not null,
  voto boolean not null,
  created_at timestamptz not null default now(),
  unique (grupo, quem, place_k)
);

-- Resumo por lugar que o app lê
create or replace view resumo with (security_invoker = true) as
select place_k,
  round(avg(preco))::int as preco,
  round(avg(gasto))::int as gasto,
  round(100.0 * avg(case when valeu then 1 when not valeu then 0 end))::int as valeu,
  count(valeu) as n_valeu,
  (array_agg(fila order by created_at desc) filter (where fila is not null and created_at > now() - interval '2 hours'))[1] as fila_agora
from avaliacoes group by place_k;

-- Segurança: qualquer pessoa pode ler e mandar, ninguém pode apagar ou alterar
alter table links enable row level security;
alter table avaliacoes enable row level security;
alter table grupos enable row level security;
alter table votos enable row level security;

create policy "ler links" on links for select using (true);
create policy "mandar link" on links for insert with check (true);
create policy "ler avaliacoes" on avaliacoes for select using (true);
create policy "mandar avaliacao" on avaliacoes for insert with check (true);
create policy "ler grupos" on grupos for select using (true);
create policy "criar grupo" on grupos for insert with check (true);
create policy "ler votos" on votos for select using (true);
create policy "votar" on votos for insert with check (true);
create policy "mudar voto" on votos for update using (true) with check (true);

-- Permissões (projetos novos do Supabase não liberam as tabelas automaticamente)
grant usage on schema public to anon, authenticated;
grant select, insert on links, avaliacoes, grupos to anon, authenticated;
grant select, insert, update on votos to anon, authenticated;
grant select on resumo to anon, authenticated;
grant usage on all sequences in schema public to anon, authenticated;

-- Lugares que as pessoas sugerem (o robô confere se existe em BH e põe no mapa)
create table if not exists sugestoes (
  id bigint generated always as identity primary key,
  nome text not null check (char_length(nome) between 3 and 80),
  ig text check (ig is null or ig ~ '^[A-Za-z0-9_.]{1,30}$'),
  bairro text check (bairro is null or char_length(bairro) <= 60),
  cat text check (cat is null or cat in ('burger','bar','jap','pizza','mex','cafe','brunch','doce')),
  created_at timestamptz not null default now()
);
alter table sugestoes enable row level security;
create policy "ler sugestoes" on sugestoes for select using (true);
create policy "mandar sugestao" on sugestoes for insert with check (true);
grant select, insert on sugestoes to anon, authenticated;
grant usage on all sequences in schema public to anon, authenticated;
