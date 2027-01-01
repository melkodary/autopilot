# The page in React

**Status:** approved on 1 January 2027, not built. It comes from
[the ideas](https://github.com/melkodary/autopilot/blob/7d815222ab17fc72e09575674463c8b021393154/docs/ideas.md), "Write the page in
TypeScript, and maybe React".

The page changes many times a day, mostly by agents. Today each change is made with helpers that exist only here: `el()` and `put()` in `page/dom.js`, `draw()`
in `deck.js`, and the rules against old answers in `data.js`. This moves all of it to React and TypeScript, so that a screen is extended in a style most
people and agents know, and a changed field of an answer is an error before it is a blank on the page.

**Nothing looks or works differently**, except for three things:

- Addresses are normal ones: `/queue/one-dark`, not `#queue/one-dark`. Old `#` links open the overview.
- **Autopilot's page needs Node and packages from npm where it runs.** This ends the rule "nothing to install". Tasks run without them.
- After an update, the page needs some seconds to build itself.

## The agents

| Phase | Work | Model | Effort | Why |
|---|---|---|---|---|
| All of it | Lead and build: phases 1, 2, 4 and 5 | `opus` | `medium` | The design is settled, but it sets the patterns for every later screen, and updates must not take the page down |
| 3: simple screens | Build: `screens/` for the overview, ideas, nights, sessions and settings | `sonnet` | `medium` | They mostly read and show, and the queue screen gives the pattern for each |
| All of it | Review: which behaviour of the old page is missing, and can an update leave no page? | `opus` | `high` | About 4,000 lines are written anew. What was lost shows only to someone who reads old and new side by side |

**The first run ends after phase 2**, with a draft PR that must not be merged. The owner tries it and decides. The same session then builds phases 3 to 5 in the same PR: see
[where it stops](#where-it-stops).

## Assumed, for you to check

Riskiest first.

| # | Assumed | Why | If you disagree |
|---|---|---|---|
| 1 | Building runs code of about 30 npm packages on this Mac, with your rights. Versions are exact, `package-lock.json` has their checksums, and their install scripts are off | Every React page has this. The page was without it until now | CI builds the page, and each Mac downloads that. Then an update needs GitHub, and your own edits don't show |
| 2 | Without Node there is no page, only a screen that says what to do. Tasks still run, and `on` still works, with a warning | Shipping a built page was turned down. `watch` and the workers don't need Node | `on` refuses without Node, as it does without `gh` |
| 3 | If a build fails, the last good page goes on with the new server, and says so. A field that changed can then be missing | The server can't wait: the fix may be in Python | The server also stays at the old version until the page builds |
| 4 | One PR, a draft until all is done. Nothing else changes the page meanwhile | Two kinds of pages side by side would need two routers and two ways to read data | A PR for each phase, with the old page at another address until the end |
| 5 | Shared pieces keep their global classes, and what only one screen uses gets a CSS module | A screen's styles can then not reach another one. The shared ones stay one file to change | All classes stay global, which is less work, and a little easier to break |
| 6 | Dragging is a small hook of our own with pointer events, as React has nothing for it | @dnd-kit/core had its last release in December 2024, and its successor is before 1.0. Our rows only go up and down | `@dnd-kit/react`, one more package, whose interface may still change |
| 7 | The browser tests stay the proof, without unit tests for components | They press the real page, and already cover dragging, focus and what is typed | Vitest and Testing Library, two more packages, and a second kind of test |
| 8 | Packages are updated only when someone asks for it | Nobody else can reach this page | Dependabot opens PRs each month |

## Needs

The other tasks that change the page and were queued before this one are merged first, such as [the brake's screen](https://github.com/melkodary/autopilot/pull/65). What they
added moves too, with its tests: look at `page/` as it is then, not only at the files named here. A screen that isn't named here belongs to phase 4.
[The split styles](https://github.com/melkodary/autopilot/pull/64) should be merged as well. If they aren't, split `page.css` while you move it, and leave that PR alone.

Other drafts here name files such as `page/queue.js`. They aren't rewritten. A screen keeps its name, so that one is then `page/src/screens/queue/`.

## How it is built

### 1. Building and serving

**The files**, all in `page/`, beside the Python ones:

| Where | What |
|---|---|
| `package.json`, `package-lock.json`, `.npmrc` | `react`, `react-dom`, `react-router`, `@tanstack/react-query`. For building: `vite`, `@vitejs/plugin-react`, `typescript`, `@types/react`, `@types/react-dom`. Exact versions, as [tried](#what-was-tried). `.npmrc` has `ignore-scripts=true` and `save-exact=true` |
| `index.html`, `vite.config.ts`, `tsconfig.json`, `public/icon.svg` | One bundle, without splitting. An open tab then never asks for a file that an update removed. `strict` is on. `vite.config.ts` isn't in the `include`, or it needs `@types/node` too |
| `src/` | The page |
| `node_modules/`, `built/` | Ignored by git |

**`page/building.py`**, new, standard library only, builds the page:

- **The key** is a hash of the paths and contents of `package-lock.json`, `index.html`, `vite.config.ts`, `public/` and `src/`. A build is in `built/<key>/`, and
  `built/current` names the one that is served.
- **One build**: `npm ci` if the lock file isn't the one that was last installed, then `vite build` into a folder of its own. Only when that is done is it renamed to its key, and
  `current` written with `store.write_whole`. The current build and the one before it stay.
- **When**: as `ui.py` starts, and whenever the files have changed and then been the same for two looks, a second apart. In a thread, so the page answers meanwhile.
- **Never two at once**: a lock file in `built/`. Who waited for it looks first whether the key is there by now. **The lock doesn't survive `os.execv`, but `npm` and `vite` do**, and a second
  `npm ci` deletes the packages under them. So before the page starts again, it ends the process group of its build and waits for it. The program that starts next builds.
- **If it fails**, `current` stays. The same files are tried again after a minute, because the network may be back. Each step ends after 5 minutes.
- It imports nothing beyond `core/`, because [an older version imports it](../../AGENTS.md) during the update.

**`page/ui.py`**:

- Everything that answers with data, and every action, goes under `/api`: `/api/queue`, `/api/order`, `/api/mockup`. Nothing else about them changes.
- `/assets/…` is looked up in both builds that are kept, as a page may be loading while the build changes, and is 404 if neither has it. `/icon.svg` comes from the current one. Every other address gives its `index.html`. So `/ui.py` gives the page, never the file.
- **`local()`**: a link from another site may open any address of the page, as it may open `/` today. Anything under `/api/` stays refused. The headers stay as they are.
- **Without any build** it gives a small page of its own: "Building the page. This takes some seconds", which loads itself again every 2 seconds. If the build failed, it gives the reason.
  Without Node: "The page needs Node 22.22 or later. Install it, then run “python3 autopilot.py on” again."
- `/api/program` gets `"page": {"building": true, "failed": ""}`.

**`core/restart.py`**: `stamp()` and `version()` go by the Python files and `built/current`, so a tab hears of a new page only once it is there. While `building` is true, the
tab says "Autopilot was updated. The new page is being built", without the button. With `failed`: "The new page couldn’t be built, so this is the one before it", and the reason.

**`core/always.py`**: without `node` and `npm` on the `PATH`, or with a Node that is too old, `on` goes on and says in its answer that the page needs them. `on` is what keeps the `PATH` for macOS.

**While you work on the page**: `python3 tests/shots.py --dev` serves the made-up tasks with Vite's own server, where a saved file shows at once. Vite hands `/api` on:

- It has to give the page's own server its own address as `Host` and `Origin`, or every button is refused. It may change `Origin` only if that was Vite's own
  address. Otherwise any website could press buttons through it.
- Vite puts a script into `index.html` that the page's Content-Security-Policy forbids, so a small plugin takes the policy out, in `serve` only.

### 2. The queue screen, and the patterns

| Today | Then |
|---|---|
| `address.js` | `src/routes.tsx`, with `createBrowserRouter`. The screens and their parts stay as in `LEVELS`, and `*` is "Not found" |
| `data.js`, and each `fetch` in the other files | `src/api/`: `client.ts` has the one `fetch`, `queries.ts` a hook for each answer, such as `useQueue()`, and `server.ts` the types from `server.d.ts` |
| `el()`, `put()`, `draw()` | Components. `src/parts/` has those that several screens use: `Panel`, `Chip`, `Icon`, `Row`, `Notice` |
| `move.js` | `src/hooks/useDrag.ts`, for the queue, the overview and the tasks of a group |
| `form.js`, `settings.js`: values kept in the module | `src/drafts.tsx`, a context above the routes, so what is typed outlives its screen |
| `*.css` | `src/styles/` for what is shared. `Queue.module.css` beside the screen for its own, with its rules from `narrow.css` at the end |

**This phase has all that a row of the queue shows**, because the other screens use the same pieces: what it unfolds to (`front` in `task.js`) with merging, conflicts, the next step
and its buttons, the pieces of a report, the ticks for a group, and the quick controls and "Room to run" at the side.

**Rules for data**, which `data.js` has today and which are easy to lose:

- **How often each is read.** Nothing is read while the tab is hidden, and all of it is read once it is looked at again:

  | Answer | When |
  |---|---|
  | `/program`, `/sessions` | Every 10 seconds |
  | `/brake` | Every 15 seconds, with `?lines=1` only on its own screen |
  | `/live`, `/session` of a run that works | Every 5 seconds, while it is on the screen |
  | `/decisions?session=` | Every 2 seconds, while a question waits for its answer |
  | `/ideas` | Every 2 seconds, while the answer says `reading` |
  | `/check?task=` | Once when a task or its decisions are opened. Then the queue again |
  | `/queue` | Also at once when `/program` names other running tasks than the queue |
  | All others | Every 60 seconds |

- **`networkMode: 'always'`**, for reading and for actions. By default TanStack Query waits while the Mac is offline, and would send a press later. The server is on this Mac.
- `/queue-saved` shows only until the first `/queue` is there, also after a change.
- **An answer that was asked for before a change never shows after it.** A change cancels the reading, shows itself at once and then reads again. This holds for the order, an edit,
  a setting and a mark. If it is refused, the page shows what the server has.
- No new queue is shown during a drag.
- A lost connection is tried again for 15 seconds when reading. An action is never sent twice.
- `X-Version` is looked at on every answer, also on one that isn't OK.
- What a worker wrote isn't kept once its screen is closed: `gcTime: 0` for `/live`, `/session` and `/step`.

**Rules for the screen:**

- Every element keeps its `id`, and rows their `data-to`. The tests and the focus go by them.
- Closing a screen goes back to where you were, with the focus on the row you came from.
- Escape, left and right work as now: not in a text field, during a drag, or while the browser asks something.
- What is unfolded stays so after a reload, and unfolding doesn't move the row under the pointer.
- Leaving the page with something unsent asks first.
- `dangerouslySetInnerHTML` is used nowhere. Names and texts come from tasks and PRs.

#### Where it stops

The other addresses say "Not moved yet". Push, open the PR **as a draft**, and report `done`:

- **The first decision in the report** is "Stopped after the queue screen, so that you can try it". Its `other_way` is "Build phases 3, 4 and 5 of docs/specs/2027-01-01-react-design.md in this PR, then
  mark it as ready". The owner sends that from the page, and it is as large as it says: build all of it then.
- **In `left`**: how to try the queue with `shots.py --dev`, from which folder. In `noticed`: what was harder than in the old page.
- **The tests of screens that aren't moved fail**, and so does CI. The report names them. `Rules`, the types and the tests of the queue pass.
- What was built is reviewed in this run too, and the rest in the next one.
- The spec stays, and its status says "Phases 3, 4 and 5 are not built".

If the owner doesn't want to go on, they close the PR, and `main` never had any of it.

### 3. The simple screens

The overview, ideas, nights with their runs, sessions and settings. Who builds these changes nothing in `src/api/`, `src/parts/` and `src/hooks/`, and asks the lead
for what is missing there. The lead works on phase 4 at the same time.

### 4. The screens that keep something

The screens of a task and of a group, the form, decisions, the session with its live panel, mockups, room with its marks, and the brake with its graph. The session reads only what is new (`after`), and what is selected in it stays
selected while more comes.

### 5. Cleaning up

- **The old page goes**: `page/*.js`, `page/*.css`, `page/page.html`, `page/server.d.ts`, and the `tsconfig.json` in the root. `README.md` shows `page/public/icon.svg`.
- **The tests that use the page** check the same things as before: `test_shots.py`, `SessionPage` and the policy's hashes in `test_session.py`, `test_mockups.py` and `test_page.py`. How they get there
  changes, and no check is dropped or made weaker, except one:
  - React shows a change a moment later, so a check after a press waits for it. A typed value is set as [tried](#what-was-tried).
  - They import `/data.js` and `/deck.js`, which are gone. `fresh()` sends `visibilitychange` and waits for the answers. What a test changed inside `data.js`, such as the nights in
    `SESSIONS`, it gives as an answer of `fetch`.
  - **The exception**: `SESSIONS` wants a link to be a new element after a reading (`document.activeElement !== link`). React keeps it, which is better. That the focus and the place stay is still checked.
  - In `test_mockups.py`, the hostile mockup and the refused addresses go to `/api/check` and `/api/queue`. With the old ones they would pass and prove nothing.
  - "A lost connection is tried again" is tested in the browser, as `page/dom.js` is gone.
- **`tests/shots.py`** takes addresses such as `/queue/one-dark`, builds once before it serves, and gets `--dev`.
- **`tests/base.py`**: `copy()` leaves out `node_modules`. **The stand-in for `npm` and `vite` is only for the tests of `building.py`**, which run on a copy without `built/` too. In `Base.setUp`, beside that
  for `gh`, it would put a fake page into the real `built/`, and the owner's page would show it. All other tests use a real build that is made before they start.
- **`tests/test_rules.py`**: the rules on types, colours and statuses read the new files. The one on imports and the one on the order of styles go, since TypeScript and Vite refuse or do
  that. A new one: no `dangerouslySetInnerHTML`, and no version in `package.json` with `^` or `~`.
- **`tests/check_types.py`** uses the `tsc` from `page/node_modules`, and checks `src/` and the answers as now.
- **CI**: both jobs get Node 24 and `npm ci` in `page/`. `test` also builds the page first.
- **`AGENTS.md`**, under "Settled": "Python uses only the standard library. The page is React and TypeScript, built by Vite where autopilot runs. Nothing built is committed.
  Add a package only if the owner agrees." Under "Verify", `shots.py --dev` and the new paths. The paragraph on updates stays, and names `building.py`.
- **`README.md`** asks for Node 22.22 or later, for the page. **`docs/how-it-works.md`** gets how the page is built, when that fails, and where its files are.

## Acceptance checks

Building and updates, each on a copy with the stand-in for `npm`:

- [ ] Given no build, when the page starts, then `/` says "Building the page" and `/api/queue` answers. Once the build ends, `/` has `<title>Autopilot</title>`.
- [ ] Given a build and a file in `src/` that changes, then `X-Version` stays the same until the new build is there, and then changes. The program doesn't start again.
- [ ] Given a build that fails, then `/` gives the one before, `/api/program` has the reason, and `X-Version` is the same. When the file is put right, the new one is served.
- [ ] Given a build that is killed halfway, then the next start builds again, and never serves the half.
- [ ] Given two pages started at once on the same files, then one build runs, and both serve it.
- [ ] Given a `.py` file and one in `src/` that change together, and a build that takes 5 seconds, then never more than one `npm` or `vite` runs, and the new page is served by the new program.
- [ ] Given no `node` on the `PATH`, then `/` says what to do, `watch` starts a task, and `on` works and says what the page needs.
- [ ] Given the version on `main` is running, when this one's files replace it, then the page starts again by itself, and a tab that is open says that autopilot was updated. Do this by hand once.

Serving:

- [ ] `/queue/one-dark` opened directly shows that task. `/nope` shows "There is nothing at this address".
- [ ] With `Sec-Fetch-Site: cross-site`, `/queue/one-dark` is 200 and `/api/queue` is 403. An action with `Origin: http://evil.example` is 403, also through `shots.py --dev`.
- [ ] `/ui.py`, `/building.py` and `/src/main.tsx` never give the text of these files.

The page:

- [ ] Every test on `main` that opens or serves the page, in `test_shots.py`, `test_session.py`, `test_mockups.py` and `test_page.py`, is there and passes. The PR lists each one whose checks changed in more than how they press or wait.
- [ ] Given a browser that is set to offline but reaches this Mac, when a switch is pressed, then it is sent at once.
- [ ] Given a reading of the queue that takes 3 seconds, when a row is moved meanwhile, then the old order never shows again.
- [ ] Given half a task typed in the form, when you go to the queue and back, then it is still there.
- [ ] `python3 tests/shots.py` and the same with `--merged`, on `main` and on this branch, show the same in all 4 looks. Every picture that differs is looked at, and the PR says why it does.
- [ ] `git ls-files page` has no `.js`, no `built/` and no `node_modules/`.

**Verify with:**

```
python3 tests/check_types.py
python3 tests/test_autopilot.py Page Rules
python3 tests/test_autopilot.py Shots SessionPage Mockups
python3 tests/shots.py
python3 tests/shots.py --merged
```

CI runs all tests on the PR.

## What was tried

On 1 January 2027, with Node 25.8 on an Apple silicon Mac, and a small page with a router, one reading of `/queue` and a CSS module:

- **Versions that fit together**: react and react-dom 19.3.1, react-router 8.5.5, @tanstack/react-query 5.109.0, vite 8.4.6, @vitejs/plugin-react 6.4.0, typescript 7.1.2, @types/react 19.3.4,
  @types/react-dom 19.3.0. 30 packages, 92 MB, and no known security problem in them. `react-router` needs Node 22.22 or later, the highest of them. npm only warns about an older one.
- **It is fast**: installing took 5.5 seconds the first time and 0.8 after that, and building 1.2. The whole page will take longer.
- **It works with install scripts off**, and under the page's Content-Security-Policy as it is, also when `/queue/two-search` is opened directly.
- **Vite's server in front of today's**: an action from its own page was taken, and one from `http://evil.example` was refused.
- **In a browser test**, React doesn't see `input.value = 'b'`, nor an event without `bubbles: true`. Set the value with the setter of `HTMLInputElement.prototype`, then send the event with `bubbles: true`.
  After `click()` the old text is still there, and the new one 50 ms later.

## Out of scope

- Any change to how the page looks or what it can do, also small ones that are easy now.
- Changes to the answers, other than `page` in `/api/program`.
- Keeping `#` links, a package for dragging or for components, and rendering on the server.
- The Python side in TypeScript.

## Decided already

- A complete move, with a router and React's usual way to read data. Not React beside the old page.
- React's own way for dragging, and the styles split up.
- It is built where it runs, at the start and after an update. CI builds it too. Nothing built is committed, and a failed build leaves the last good one in place.
- The queue screen comes first and is a real first step. No comparison of the two is measured.

## Agent may decide

Names and folders inside `src/`, how the drafts are kept, which component holds which state, where the tests go, and how the work in phase 3 is ordered.
