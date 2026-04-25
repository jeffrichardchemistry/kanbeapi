# Kanbe API v1 - Guia para Agentes

Este guia serve para um agente (ex.: Copilot no VS Code) conseguir atualizar tarefas automaticamente no Kanbe durante desenvolvimento.

## 1. Objetivo

Permitir que o agente:

1. Leia o board alvo.
2. Crie tarefas para etapas novas.
3. Atualize tarefas em progresso/concluidas/bloqueadas.
4. Crie e atualize subtarefas.
5. Remova tarefas/subtarefas quando necessario.

## 2. Configuracao

Use o arquivo [kanbe_api_config.yml](kanbe_api_config.yml) nesta pasta.

Campos minimos (obrigatorios para primeiro uso):

- `kanbe.base_url`
- `kanbe.api_key`
- `kanbe.default_board_id`

Checklist rapido antes de rodar:

1. Definir `kanbe.api_key`.
2. Definir `kanbe.default_board_id` com um board valido do seu ambiente.
3. (Opcional) Definir `kanbe.default_column_id` para fixar a coluna de criacao.
4. (Opcional) Ajustar `filters.allowed_board_ids` para restringir uso.

Campos recomendados para evitar divergencia entre scripts/notebook/agente:

- `kanbe.api_base_path` (padrao: `/api/v1`)
- `kanbe.request_timeout_seconds`
- `task_defaults.*` para definir padrao de preenchimento dos campos de task/subtask

### Politica de criacao de tasks (task_defaults)

O bloco `task_defaults` permite configurar como o agente preenche o payload.

Campos suportados (1 variavel por campo):

- `instruction_text`
- `assignee_name`
- `client_label`
- `client_color`
- `priority`
- `priority_color`
- `product_label`
- `product_color`
- `task_size`
- `start_date`
- `due_date`
- `description_default`
- `create_subtasks_when_needed`
- `default_subtask_kind`
- `default_subtask_size`

Regra importante:

- Se um campo estiver `null` no yml, o agente nao envia esse campo no payload.
- Se um campo estiver `"auto"`, o agente infere valor automaticamente.
- Se o campo vier no JSON da task, o valor do JSON tem prioridade sobre o default do yml.

Sugestao de uso inteligente:

- Campos humanos (normalmente `null` no yml): `assignee_name`, `client_label`, `client_color`.
- Campos IA (normalmente `"auto"`): `priority`, `task_size`, `start_date`, `due_date`, `default_subtask_kind`, `default_subtask_size`.

Heuristicas automaticas atuais no script:

- `priority`: palavras de urgencia/bloqueio -> `Alta`; termos de baixo impacto -> `Baixa`; senao `Media`.
- `task_size`: considera complexidade do texto + quantidade de subtasks + prioridade.
- `start_date`: data atual.
- `due_date`: calculada por prioridade/esforco.
- `default_subtask_kind`: tende a `codereview` para itens com review/teste/validacao; senao `task`.
- `default_subtask_size`: ajustado pelo tamanho da task pai.

### Padrao de URL recomendado

Para reduzir erro de concatenacao:

1. Guardar `base_url` sem `/api/v1` (ex.: `https://kanbe.tech`)
2. Guardar `api_base_path` separado (ex.: `/api/v1`)
3. Montar endpoint final como `base_url + api_base_path + rota`

Exemplo:

- `https://kanbe.tech` + `/api/v1` + `/me` -> `https://kanbe.tech/api/v1/me`

### Prioridade da API key

Padrao adotado neste projeto:

1. Usar somente `kanbe.api_key` no `kanbe_api_config.yml`

Isso elimina divergencia entre notebook e agente por troca silenciosa de chave via ambiente.

## 3. Regras importantes de autenticacao e permissao

1. Header obrigatorio: `Authorization: Bearer <api_key>`.
2. A API herda as permissoes do usuario dono da key.
3. Se o plano/grupo nao tiver acesso, endpoints retornam `403`.
4. Se a key estiver invalida/revogada, retorna `401`.
5. Respeitar rate limit (`429`), usando backoff e retry.

## 4. Todas as funcoes da API v1

### 4.1 Saude e identidade

- `GET /api/v1/health`: status da API.
- `GET /api/v1/me`: usuario autenticado pela key.

### 4.2 Boards e leitura de tarefas

- `GET /api/v1/boards`: lista boards acessiveis.
- `GET /api/v1/boards/{board_id}/tasks`: lista tasks do board.

Filtros suportados em `GET /boards/{board_id}/tasks`:

- `page`, `per_page`
- `sort`, `direction`
- `q`, `status`
- `assignee`, `priority`, `client_label`, `product_label`
- `task_size`
- `due_from`, `due_to`, `start_from`, `start_to`

### 4.3 Colunas e tasks

- `POST /api/v1/boards/{board_id}/columns`: cria coluna.
- `POST /api/v1/boards/{board_id}/tasks`: cria task.
- `PATCH /api/v1/tasks/{task_id}`: atualiza task (canonica).
- `POST /api/v1/tasks/{task_id}/toggle-completed`: alterna concluida (legado).
- `POST /api/v1/tasks/{task_id}/move`: move entre colunas (legado).
- `DELETE /api/v1/tasks/{task_id}`: remove task + subtasks em cascata.

### 4.4 Subtasks

- `GET /api/v1/tasks/{task_id}/subtasks`: lista subtasks.
- `POST /api/v1/tasks/{task_id}/subtasks`: cria subtask.
- `PATCH /api/v1/subtasks/{subtask_id}`: atualiza subtask.
- `DELETE /api/v1/subtasks/{subtask_id}`: remove subtask.

## 5. Payloads de referencia

### 5.1 Criar task

```json
{
  "title": "Implementar endpoint",
  "description": "Detalhes da tarefa",
  "assignee_name": "Dev A",
  "priority": "Alta",
  "priority_color": "#f97316",
  "client_label": "Cliente X",
  "client_color": "#2563eb",
  "product_label": "Backend",
  "product_color": "#7c3aed",
  "task_size": "M",
  "start_date": "2026-04-25",
  "due_date": "2026-04-30",
  "column_id": 123
}
```

### 5.2 Atualizar task (PATCH)

```json
{
  "title": "Implementar endpoint v2",
  "completed": false,
  "is_blocked": false,
  "column_id": 124,
  "priority": "Media"
}
```

### 5.3 Criar subtask

```json
{
  "title": "Escrever testes",
  "description": "Cobrir cenarios de erro",
  "size": "P",
  "due_date": "2026-04-28",
  "kind": "task"
}
```

### 5.4 Atualizar subtask

```json
{
  "is_completed": true,
  "is_blocked": false,
  "kind": "codereview"
}
```

## 6. Fluxo recomendado para agentes

1. Validar key com `GET /api/v1/me`.
2. Listar boards (`GET /api/v1/boards`) e confirmar acesso ao `default_board_id`.
3. Ler estado atual (`GET /api/v1/boards/{board_id}/tasks`).
4. Para cada novo item de trabalho:
   - criar task via `POST /boards/{board_id}/tasks`.
5. Para itens em andamento:
   - atualizar via `PATCH /tasks/{task_id}`.
6. Para etapas menores:
   - criar/atualizar subtasks.
7. Ao concluir:
   - marcar `completed=true` via `PATCH`.
8. Em itens removidos/cancelados:
   - usar `DELETE` com cuidado.

## 7. Exemplo de chamadas (cURL)

### 7.1 Validar autenticacao

```bash
curl -X GET "http://127.0.0.1:8595/api/v1/me" \
  -H "Authorization: Bearer knb_sua_api_key"
```

### 7.0 Probe rapido recomendado

Rodar antes de automacoes para validar URL, chave e permissao:

```bash
python .kanbe/kanbe_api_probe.py
```

### 7.1 Upsert de tasks por arquivo JSON

Para subir tarefas de forma idempotente (sem duplicar titulo):

```bash
python .kanbe/kanbe_api_upsert_tasks.py --tasks-file .kanbe/tasks_to_push_example.json
```

O arquivo JSON pode incluir subtasks:

```json
[
  {
    "title": "Task principal",
    "description": "Descricao detalhada",
    "subtasks": [
      "Checklist 1",
      {"title": "Checklist 2", "description": "Detalhe", "kind": "task", "size": "P"}
    ]
  }
]
```

Modo simulacao (nao escreve na API):

```bash
python .kanbe/kanbe_api_upsert_tasks.py --tasks-file .kanbe/tasks_to_push_example.json --dry-run
```

### 7.2 Listar tasks do board

```bash
curl -X GET "http://127.0.0.1:8595/api/v1/boards/3/tasks" \
  -H "Authorization: Bearer knb_sua_api_key"
```

### 7.3 Criar task

```bash
curl -X POST "http://127.0.0.1:8595/api/v1/boards/3/tasks" \
  -H "Authorization: Bearer knb_sua_api_key" \
  -H "Content-Type: application/json" \
  -d '{"title":"Nova task via agente","status":"open"}'
```

## 8. Tabela rapida de erros

- `400`: payload invalido.
- `401`: key ausente/invalida/revogada.
- `403`: sem permissao/plano para recurso.
- `404`: recurso nao encontrado.
- `409`: conflito (ex.: coluna duplicada).
- `429`: rate limit excedido.
- `503`: API desabilitada/indisponivel.

### 8.1 Diagnostico rapido para `403`

Se `GET /me` ou `GET /boards/{id}/tasks` retornar `403`:

1. Confirmar se a chave usada no agente e a mesma chave que funciona no notebook.
2. Confirmar se o `base_url` aponta para o ambiente correto (local vs remoto).
3. Verificar se o usuario da key tem acesso ao board alvo (`default_board_id`).
4. Validar se existe restricao de IP/origem/WAF no endpoint remoto.
5. Testar em modo local (`execution.mode: local`) com API local em execucao.

## 9. Boas praticas para automacao

1. Nunca comitar a API key real no repositório.
2. Usar `PATCH /tasks/{task_id}` como caminho preferido para atualizacoes.
3. Executar em batches pequenos e com retry exponencial.
4. Registrar `external_id -> task_id` localmente para idempotencia.
5. Sempre executar leitura final para confirmar persistencia.
