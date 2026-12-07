from sqlalchemy import select

from app.models import StudyProgram


async def study_program_id(session, code="SE"):
    value = await session.scalar(select(StudyProgram.id).where(StudyProgram.code == code))
    if value is None:
        program = StudyProgram(code=code, name=f"Study program {code}")
        session.add(program)
        await session.flush()
        value = program.id
    return value
