# Step 1 — Create a Feature Branch

[Table of Contents](README.md) | [Next: Step 2 →](step-02-infrastructure-audit.md)

**In this chapter**

- [1.1 Check the current Git status](#11-check-the-current-git-status)
- [1.2 Synchronize the main branch](#12-synchronize-the-main-branch)
- [1.3 Create a new feature branch](#13-create-a-new-feature-branch)
- [1.4 Push the feature branch to GitHub](#14-push-the-feature-branch-to-github)
- [1.5 Verify the branch](#15-verify-the-branch)

---

**Objective:** Create an independent branch for the Azure App Service migration without affecting the existing `main` branch or production website.

## 1.1 Check the current Git status

Open your SkillPulse SG project in VS Code and run the following command in PowerShell:

```powershell
git status
```

**Why:** We need to ensure that there are no uncommitted changes before creating a new branch. Otherwise, unrelated changes may be carried into the new branch.

Expected result:

```text
On branch main
Your branch is up to date with 'origin/main'.

nothing to commit, working tree clean
```

## 1.2 Synchronize the main branch

```powershell
git switch main
git pull --ff-only origin main
```

**Why:** We want to create our new feature branch from the latest version of the project on GitHub.

The `--ff-only` option prevents Git from automatically creating an unnecessary merge commit. If the command fails, investigate before proceeding.

## 1.3 Create a new feature branch

```powershell
git switch -c feature/adam/app-service-migration
```

**Why:** A feature branch allows us to modify and test the new App Service architecture independently while keeping the existing main branch unchanged.

We use the following naming convention:

```text
feature/<developer-name>/<task-name>
```

This naming convention will later help GitHub Actions identify the intended deployment environment.

| **Branch pattern** | **Future deployment environment** |
| --- | --- |
| `feature/adam/**` | Adam DEV |
| `feature/arun/**` | Arun DEV |
| `feature/hanita/**` | Hanita DEV |
| `main` | Adam PROD |

Branch naming controls deployment routing, while actual deployment permissions will be enforced separately through GitHub and Azure security configurations.

## 1.4 Push the feature branch to GitHub

```powershell
git push -u origin feature/adam/app-service-migration
```

**Why:** The branch currently exists on your local computer only. Pushing it to GitHub makes it available for collaboration and automated CI testing.

The `-u` option establishes an upstream tracking relationship, allowing us to use `git push` and `git pull` without specifying the branch name every time.

## 1.5 Verify the branch

```powershell
git branch -a
```

Expected result:

```text
* feature/adam/app-service-migration
  main
  remotes/origin/feature/adam/app-service-migration
  remotes/origin/main
```

The asterisk (`*`) indicates the currently active branch.

![1.5 Verify the branch — reference image (original page 3)](../images/app-service-migration/page-003-image-01.png)

**Existing production remains unaffected**

No Azure resources are created, modified or deleted during this step under the currently inspected CI configuration.

You can also verify the branch and CI results on GitHub:

[GitHub Branches](https://github.com/adamleongsg/skillpulse-sg/branches) · [GitHub Actions](https://github.com/adamleongsg/skillpulse-sg/actions)

---

[Table of Contents](README.md) | [Next: Step 2 →](step-02-infrastructure-audit.md)
