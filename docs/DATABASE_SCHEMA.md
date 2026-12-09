# Database Schema

Two stores, each doing what it is good at:

- **PostgreSQL**: structured data with relationships (users, documents, conversations).
- **Qdrant**: vectors for semantic search.

Status: **designed**. Tables are created by Alembic migrations, in the phase noted.

## PostgreSQL

```
users 1───* documents 1───* document_pages
  │
  └──1───* conversations 1───* messages
```

### `users` (table created in Phase 2 because documents need an owner; login routes come in Phase 8)
| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| email | VARCHAR(255) UNIQUE NOT NULL | login name |
| password_hash | VARCHAR(255) NOT NULL | bcrypt; never the plain password |
| created_at | TIMESTAMPTZ | default now() |

### `documents` (Phase 2)
| Column | Type | Notes |
|---|---|---|
| id | UUID PK | also used as `doc_id` in Qdrant |
| user_id | UUID FK → users.id ON DELETE CASCADE | owner |
| filename | VARCHAR(255) | original name |
| page_count | INT | |
| chunk_count | INT | |
| status | VARCHAR(20) | `processing` / `ready` / `failed` |
| created_at | TIMESTAMPTZ | |

### `document_pages` (Phase 2, used by `document_reader`)
| Column | Type | Notes |
|---|---|---|
| id | BIGSERIAL PK | |
| document_id | UUID FK → documents.id ON DELETE CASCADE | |
| page_number | INT | 1-based |
| text | TEXT | |
| | UNIQUE(document_id, page_number) | |

### `conversations` (Phase 7)
| Column | Type | Notes |
|---|---|---|
| id | UUID PK | |
| user_id | UUID FK → users.id ON DELETE CASCADE | |
| title | VARCHAR(255) | first question, shortened |
| created_at / updated_at | TIMESTAMPTZ | |

### `messages` (Phase 7, searched by `memory_search`)
| Column | Type | Notes |
|---|---|---|
| id | BIGSERIAL PK | |
| conversation_id | UUID FK → conversations.id ON DELETE CASCADE | |
| role | VARCHAR(20) | `user` / `assistant` / `tool` |
| content | TEXT | |
| tool_calls | JSONB NULL | name + args of each tool call |
| sources | JSONB NULL | citations used in an answer |
| search_vector | TSVECTOR (generated from content) | GIN index, for full-text memory search |
| created_at | TIMESTAMPTZ | |

**Why `ON DELETE CASCADE`:** deleting a user removes their documents and
conversations automatically, so no orphan rows are left behind.

**Why JSONB for `tool_calls`:** the shape differs per tool. JSONB stores it
without a table per tool, and can still be queried.

## Qdrant

Collection `chunks`: vector size **768**, distance **cosine**.

| Payload field | Type | Indexed | Purpose |
|---|---|---|---|
| user_id | keyword | yes | isolation filter on every search |
| doc_id | keyword | yes | delete-by-document, per-document search |
| filename | keyword | no | citations |
| page_start, page_end | integer | no | citations |
| chunk_index | integer | no | ordering |
| text | text | no | returned to the agent |

Point id = a UUID per chunk.
