# Shared Claude Skills

This directory is managed as a **git subtree** linked to [SFAI-Labs/claude-shared](https://github.com/SFAI-Labs/claude-shared). It contains Claude Code skills that are shared across all repos that pull from this subtree.

## How It Works

Claude Code automatically discovers skills by scanning `.claude/skills/` for subdirectories containing a `SKILL.md` file. Skills in this `shared/` directory are available to any repo that includes the subtree.

Repo-specific skills belong in `.claude/skills/local/` (not here).

## Adding a New Shared Skill

1. Create a new directory under `shared/` with a descriptive name:

   ```
   .claude/skills/shared/my-skill/
     SKILL.md          # Required
     helpers/           # Optional supporting files
   ```

2. Write a `SKILL.md` with frontmatter:

   ```yaml
   ---
   name: my-skill
   description: Use when [specific trigger]. Provides [what it does].
   allowed-tools: Read, Grep, Glob  # Optional, omit for full access
   ---

   Your instructions here.
   ```

3. The `description` field is critical -- it's how Claude decides when to invoke the skill. Be specific about **what** the skill does and **when** to use it.

4. Commit and push the changes back to the shared repo (see below).

## Syncing

### Pull latest shared skills into your repo

```bash
git subtree pull --prefix=.claude/skills/shared skills-repo main --squash
```

### Push changes back to the shared repo

```bash
git subtree push --prefix=.claude/skills/shared skills-repo main
```

### First-time setup (for new repos)

```bash
git remote add skills-repo https://github.com/SFAI-Labs/claude-shared.git
git fetch skills-repo
git subtree add --prefix=.claude/skills/shared skills-repo main --squash
```

Your repo must have at least one commit before running `subtree add`.

## Guidelines

- **One skill per directory** -- keep skills focused and single-purpose.
- **Write clear descriptions** -- vague descriptions mean Claude won't discover the skill.
- **Test discovery** -- after adding a skill, ask Claude "What skills are available?" to verify.
- **Don't edit shared skills for repo-specific needs** -- use `.claude/skills/local/` instead.
- **Supporting files are loaded on demand** -- reference them explicitly in your `SKILL.md`.
