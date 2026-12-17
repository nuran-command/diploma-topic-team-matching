from sqlalchemy import text

from app.schemas.workflow import SubmissionSnapshot

SNAPSHOT_QUERY = text(
    """
    SELECT jsonb_build_object(
        'version', 'v1',
        'captured_at', statement_timestamp(),
        'team', jsonb_build_object(
            'id', t.id, 'name', t.name, 'max_team_size', t.max_team_size,
            'leader_user_id', leader.user_id,
            'members', (
                SELECT jsonb_agg(jsonb_build_object(
                    'role_in_team', m.role_in_team, 'is_leader', p.id = t.leader_id,
                    'profile', jsonb_build_object(
                        'user_id', u.id, 'full_name', u.full_name,
                        'primary_role', p.primary_role, 'bio', p.bio,
                        'preferred_methodologies', p.preferred_methodologies,
                        'program', jsonb_build_object('id', pr.id, 'code', pr.code, 'name', pr.name),
                        'skills', COALESCE((
                            SELECT jsonb_agg(jsonb_build_object(
                                'skill_id', s.id, 'name', s.name, 'category', s.category,
                                'proficiency', ps.proficiency_level) ORDER BY s.id)
                            FROM student_skills ps JOIN skills s ON s.id = ps.skill_id
                            WHERE ps.profile_id = p.id
                        ), '[]'::jsonb),
                        'interests', COALESCE((
                            SELECT jsonb_agg(jsonb_build_object('id', i.id, 'name', i.name) ORDER BY i.id)
                            FROM student_interests pi JOIN interests i ON i.id = pi.interest_id
                            WHERE pi.profile_id = p.id
                        ), '[]'::jsonb)
                    )
                ) ORDER BY u.id)
                FROM team_members m
                JOIN student_profiles p ON p.id = m.profile_id
                JOIN users u ON u.id = p.user_id
                JOIN study_programs pr ON pr.id = p.program_id
                WHERE m.team_id = t.id AND m.invitation_status = 'ACCEPTED'
            )
        ),
        'topic', jsonb_build_object(
            'id', tp.id, 'supervisor_id', tp.supervisor_id, 'title', tp.title,
            'description', tp.description, 'expected_deliverables', tp.expected_deliverables,
            'max_team_size', tp.max_team_size,
            'prerequisites', COALESCE((
                SELECT jsonb_agg(jsonb_build_object(
                    'skill_id', s.id, 'name', s.name, 'category', s.category,
                    'min_proficiency', p.min_proficiency) ORDER BY s.id)
                FROM topic_prerequisites p JOIN skills s ON s.id = p.skill_id
                WHERE p.topic_id = tp.id
            ), '[]'::jsonb),
            'required_roles', COALESCE((
                SELECT jsonb_agg(r.role ORDER BY r.role)
                FROM topic_roles r WHERE r.topic_id = tp.id
            ), '[]'::jsonb),
            'interests', COALESCE((
                SELECT jsonb_agg(jsonb_build_object('id', i.id, 'name', i.name) ORDER BY i.id)
                FROM topic_interests ti JOIN interests i ON i.id = ti.interest_id
                WHERE ti.topic_id = tp.id
            ), '[]'::jsonb)
        )
    )
    FROM teams t
    JOIN student_profiles leader ON leader.id = t.leader_id
    JOIN topics tp ON tp.id = :topic_id
    WHERE t.id = :team_id
"""
)


async def capture_snapshot(session, team_id, topic_id):
    value = await session.scalar(
        SNAPSHOT_QUERY, {"team_id": team_id, "topic_id": topic_id}
    )
    return SubmissionSnapshot.model_validate(value).model_dump(mode="json")
