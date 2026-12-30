from sqlalchemy import func
from sqlalchemy import select

from .base_data_model import BaseDataModel
from .db_schemas import Project


class ProjectDataModel(BaseDataModel):
    def __init__(self, db_client: object):
        super().__init__(db_client)
        self.db_client = db_client

    @classmethod
    async def create_instance(cls, db_client: object):
        instance = cls(db_client)
        return instance

    async def create_project(self, project: Project):
        async with self.db_client() as session:
            async with session.begin():
                session.add(project)
            await session.commit()
            await session.refresh(project)

        return project

    async def get_project(self, project_id: int):
        async with self.db_client() as session:
            query = select(Project).where(Project.project_id==project_id)
            project = (await session.execute(query)).scalar_one_or_none()
        return project

    async def get_project_or_create_one(self, project_id: int):
        project = await self.get_project(project_id=project_id)
        if project is None:
            project = await self.create_project(project=Project(project_id=project_id))
        return project


    async def get_all_projects(self, page: int=1, page_size: int=10):
        async with self.db_client() as session:
            async with session.begin():
                total_documents = (await session.execute(select(func.count(Project.project_id)))).scalar_one()
                page_size = max(page_size, 1)
                total_pages = (total_documents + page_size - 1) // page_size
                query = (select(Project).order_by(Project.project_id).offset((page - 1) * page_size).limit(page_size))
                projects = (await session.execute(query)).scalars().all()
                return projects, total_pages

    async def delete_project(self, project_id: int):
        async with self.db_client() as session:
            async with session.begin():
                query = select(Project).where(Project.project_id == project_id)
                project = (await session.execute(query)).scalar_one_or_none()
                if not project:
                    return False

                await session.delete(project)
        return True