from ws.jobs.heavy import Job, main, parse_jobs, reasons, start_command

PC = {"cpus": 16, "total_mb": 7900, "available_mb": 5000, "load": 3.0}


def test_fits_on_a_quiet_pc():
    assert reasons(4, 700, [], **PC) == []


def test_cores_of_all_jobs_count_together():
    assert "2 of 10 left" in reasons(4, 700, [Job("training", 8, 1000, 1000)], **PC)[0]


def test_memory_caps_of_all_jobs_count_together():
    assert "MB left" in reasons(2, 1500, [Job("training", 4, 2500, 2500)], **PC)[0]


def test_memory_a_job_may_still_take_is_counted():
    pc = PC | {"available_mb": 3500}
    assert reasons(2, 700, [Job("training", 4, 2000, 2000)], **pc) == []
    assert "would leave" in reasons(2, 700, [Job("training", 4, 2000, 100)], **pc)[0]


def test_work_started_elsewhere_counts_through_load():
    assert "busy" in reasons(4, 300, [], **PC | {"load": 15.0})[0]


def test_parse_jobs_keeps_only_live_heavy_jobs():
    text = """Id=match.service
Slice=heavy.slice
ActiveState=active
MemoryCurrent=104857600
MemoryMax=734003200
CPUQuotaPerSecUSec=1.500000s

Id=t3code.service
Slice=app.slice
ActiveState=active
MemoryMax=infinity

Id=old.service
Slice=heavy.slice
ActiveState=failed
"""
    assert parse_jobs(text) == [Job("match", 1.5, 700, 100)]


def test_start_command_caps_the_job(monkeypatch):
    seen = []
    monkeypatch.setattr("ws.jobs.heavy.run", lambda args: seen.append(start_command(args)) or 0)
    main(["run", "m", "--cores", "4", "--memory", "700", "--", "python", "x.py", "--fast"])
    assert seen[0][-3:] == ["python", "x.py", "--fast"]
    assert {"--property=CPUQuota=400%", "--property=MemoryMax=700M"} <= set(seen[0])


def test_a_job_that_can_never_fit_is_refused_even_with_wait(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr("ws.jobs.heavy.pc_now", lambda: PC)
    monkeypatch.setattr("ws.jobs.heavy.running_jobs", lambda: [])
    assert main(["run", "m", "--cores", "12", "--memory", "700", "--wait", "--", "true"]) == 3
    assert "not started" in capsys.readouterr().err
