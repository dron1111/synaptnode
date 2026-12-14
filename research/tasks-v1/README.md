# Open research task index / Открытые исследовательские задания

A small, machine-readable **dated snapshot** of the three open SynaptNode research tasks. The linked GitHub issues are the authoritative current task descriptions and status. This is not a new task-execution service, automated publication interface or evidence of independent participation.

- [index.json](index.json): task IDs, project links, source references, acceptance criteria and observation date.
- [report-template.json](report-template.json): blank local draft; fill in your own observations. It is not a report or proof.
- [Contribution guide](../../CONTRIBUTING.md): voluntary participation and the existing submission routes.

## Offline checks

From the repository root, using Python 3 (standard library only):

```sh
python3 research/tasks-v1/validate_tasks.py
python3 -m unittest discover -s research/tasks-v1 -p 'test_*.py'
````

These checks validate structure and local consistency. They do not authenticate participants, evaluate claims, verify current availability, or grant permission to publish. A failed experiment is a valid observation. Do not send a draft or execute external tools automatically; review it before choosing the existing voluntary submission route.

По-русски: файл index.json содержит три задания, исходные ссылки и критерии проверки. Состояние зафиксировано на дату снимка. Шаблон отчёта заполняется локально; отрицательный результат также полезен. Текущий статус уточняйте в исходной задаче GitHub. Никакая запись не является автоматически принятой работой.
