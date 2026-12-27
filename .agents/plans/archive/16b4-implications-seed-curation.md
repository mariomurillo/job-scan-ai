# Plan 16b4. Semilla de `implications.json` y proceso de curación

Continuación de `16b3-implications-model.md` (mismo agente). Todos los ids de abajo son `canonical` reales de `backend/app/nlp/data/hard_skills.json` salvo los marcados como **nuevos**.

## Canónicos nuevos en la taxonomía (añadir a `hard_skills.json`, sube `nlp/data/VERSION`)
`orm` (alias `object-relational mapping`), `nosql` (alias `nosql database`, `nosql databases`), `containerization` (alias `containers`), `message queues` (alias `message queue`, `messaging systems`, `message broker`), `frontend development`, `backend development`. Los golden se regeneran dentro de la conciliación única de 16a2 si este plan llega antes; si llega después, es un commit de golden propio y justificado.

## Semilla (unas 100 relaciones `implies` y unas 15 `related`; `S` = strong, `L` = likely)
**Backend**
- S: `spring boot`→`spring`; `spring`→`java`; `hibernate`→`java`; `hibernate`→`orm`; `jpa`→`java`; `jpa`→`orm`; `junit`→`java`; `maven`→`java` (L); `gradle`→`java` (L); `django`→`python`; `flask`→`python`; `fastapi`→`python`; `pytest`→`python`; `asp.net`→`.net`; `entity framework`→`.net`; `entity framework`→`orm`; `.net`→`c#` (L); `ruby on rails`→`ruby`; `laravel`→`php`; `nestjs`→`node.js`; `nestjs`→`typescript`; `node.js`→`javascript`; `kotlin`→`object-oriented programming` (L); `java`→`object-oriented programming`; `c#`→`object-oriented programming`.
- API: `rest api`→`api design` (L); `grpc`→`api design` (L); `graphql`→`api design` (L); `spring boot`→`backend development`; `django`→`backend development`; `fastapi`→`rest api` (L); `spring boot`→`rest api` (L); `spring boot`→`microservices` **no** (es `related`).

**Datos**
- S: `postgresql`→`sql`; `mysql`→`sql`; `mariadb`→`sql`; `sqlite`→`sql`; `sql server`→`sql`; `bigquery`→`sql`; `snowflake`→`sql`; `dbt`→`sql`; los cinco motores relacionales →`relational database`; `rds`→`relational database` (L); `mongodb`→`nosql`; `dynamodb`→`nosql`; `redis`→`nosql`; `pandas`→`python`; `numpy`→`python`; `scikit-learn`→`python`; `scikit-learn`→`machine learning`; `pytorch`→`deep learning`; `tensorflow`→`deep learning`; `keras`→`deep learning`; `deep learning`→`machine learning`; `pytorch`→`python` (L); `airflow`→`python` (L); `airflow`→`data pipelines`; `dbt`→`data pipelines` (L); `etl`→`data pipelines`; `kafka`→`message queues`; `tableau`→`data visualization`; `power bi`→`data visualization`.
- No: `sql`→cualquier motor; `spark`→`python` (también Scala y Java: `related`); `machine learning`→`python` (`related`).

**Cloud**
- S: `ec2`→`aws`; `s3`→`aws`; `lambda`→`aws`; `rds`→`aws`; `dynamodb`→`aws`; `eks`→`aws`; `ecs`→`aws`; `cloudformation`→`aws`; `bigquery`→`google cloud`; `azure devops`→`azure` (L); `aws`→`cloud computing`; `azure`→`cloud computing`; `google cloud`→`cloud computing`; `lambda`→`serverless`; `eks`→`kubernetes`; `openshift`→`kubernetes`; `helm`→`kubernetes`; `ecs`→`containerization`; `docker`→`containerization`; `kubernetes`→`containerization`.
- No: `aws`→ningún servicio concreto; `kubernetes`→`docker` (`related`: admite otros runtimes); `serverless`→`lambda`.

**Frontend**
- S: `react`→`javascript`; `next.js`→`react`; `redux`→`javascript`; `react native`→`react` (L); `react native`→`mobile development`; `angular`→`typescript`; `typescript`→`javascript`; `vue.js`→`javascript`; `nuxt.js`→`vue.js`; `svelte`→`javascript`; `sass`→`css`; `tailwind css`→`css`; `react`→`frontend development`; `angular`→`frontend development`; `vue.js`→`frontend development`; `android`→`mobile development`; `ios`→`mobile development`; `swift`→`ios` (L).
- No: `react`→`html`/`css` (`related`; JSX no demuestra CSS); `javascript`→`typescript`; `javascript`→`node.js`.

**Testing**
- S: `junit`→`unit testing`; `testng`→`unit testing` (L); `pytest`→`unit testing`; `jest`→`unit testing`; `jest`→`javascript`; `cypress`→`test automation`; `playwright`→`test automation`; `selenium`→`test automation`; `jmeter`→`load testing`; `load testing`→`performance testing`; `test-driven development`→`unit testing`.
- No: `unit testing`→ningún framework; `test automation`→`selenium`; `junit`→`test-driven development`.

**DevOps**
- S: `github`→`git`; `gitlab`→`git`; `bitbucket`→`git` (L: también Mercurial en repos antiguos); `git`→`version control`; `github actions`→`ci/cd`; `gitlab ci`→`ci/cd`; `jenkins`→`ci/cd`; `circleci`→`ci/cd`; `argocd`→`ci/cd` (L); `argocd`→`kubernetes`; `github actions`→`github`; `gitlab ci`→`gitlab`; `terraform`→`infrastructure as code`; `cloudformation`→`infrastructure as code`; `pulumi`→`infrastructure as code`; `ansible`→`configuration management`; `puppet`→`configuration management`; `chef`→`configuration management`; `ansible`→`infrastructure as code` (L); `prometheus`→`monitoring`; `grafana`→`monitoring`.
- No: `ci/cd`→ninguna herramienta; `docker`→`kubernetes`; `terraform`→ningún proveedor cloud (`related` con `aws`).

El implementador escribe cada relación con su `why` y comprueba que el par de grupos está permitido; si una relación de esta lista no pasa la validación de familias, amplía `family_pairs` solo con pares entre `programming`, `data`, `cloud`, `devops` y `quality`.

## Criterio de admisión de una relación nueva (se documenta en `docs/implications.md`)
Una relación `implies` entra solo si responde "sí" a las tres:
1. **Necesidad**: ¿es imposible, o casi, haber trabajado con A sin usar B? (`strong` = imposible por definición; `likely` = existe una excepción conocida, que se anota en `why`.)
2. **Entrevista**: ¿una persona que solo ha escrito A en su CV podría defender B en una entrevista sin haber mentido?
3. **Dirección**: ¿la inversa es falsa? Si la inversa también fuera cierta, son alias y van a la taxonomía, no aquí.
Si alguna respuesta es dudosa, la relación es `related` o no entra. Las relaciones hacia un skill **más específico** se rechazan siempre.

## Proceso
- Cada cambio del archivo sube `version` (`AAAA.MM-n`) y va en un commit propio con la justificación.
- `rewrites.implications_version` (16e) guarda la versión usada; un borrador creado con otra versión se regenera, no se reutiliza (16b2).
- `scripts/check_implications.py` (también `make check-data`): ejecuta la validación de carga e imprime por cada skill el cierre transitivo a 2 saltos, para revisar a mano las cadenas que nacen al añadir una relación.

## Tests de datos (`backend/tests/nlp/test_implications_data.py`, sobre el archivo real)
1. Todos los ids existen en la taxonomía y son `hard`.
2. Pares únicos; ningún par con dos `kind`; sin autorrelaciones.
3. Sin ciclos y sin pares inversos en `implies`.
4. Todo `implies` tiene `tier` y `why` de ≥ 15 caracteres; todo par de grupos está permitido.
5. **Lista negativa fija** (nunca deben existir como `implies`, ni por cadena de ≤ 2 saltos): `java`→`spring boot`, `sql`→`postgresql`, `kubernetes`→`docker`, `git`→`github`, `javascript`→`react`, `aws`→`ec2`, `python`→`django`, `ci/cd`→`jenkins`, `machine learning`→`pytorch`.
6. **Lista positiva fija**: `spring boot`⇒`java` (2 saltos), `postgresql`⇒`sql`, `next.js`⇒`javascript` (2 saltos), `github actions`⇒`git` (2 saltos), `terraform`⇒`infrastructure as code`.
7. Snapshot del cierre transitivo a 2 saltos: cualquier cadena nueva aparece en el diff y se revisa.
8. Ningún `from` y `to` son alias del mismo canónico.

## Criterios de aceptación
1. El archivo carga sin errores y los ocho tests pasan.
2. Entre 90 y 130 relaciones `implies`, cada área de arriba con al menos 10.
3. `docs/implications.md` (inglés) explica el criterio de admisión y cómo proponer una relación.
