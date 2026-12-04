from controllers.ProjectController import ProjectController


def test_get_project_path_creates_project_directory(tmp_path):
    controller = ProjectController.__new__(ProjectController)
    controller.tenant_dir = str(tmp_path)

    project_path = controller.get_project_path(42)

    assert project_path == str(tmp_path / "42")
    assert (tmp_path / "42").is_dir()


def test_get_project_path_reuses_existing_project_directory(tmp_path):
    project_directory = tmp_path / "42"
    project_directory.mkdir()
    controller = ProjectController.__new__(ProjectController)
    controller.tenant_dir = str(tmp_path)

    project_path = controller.get_project_path(42)

    assert project_path == str(project_directory)
    assert project_directory.is_dir()
