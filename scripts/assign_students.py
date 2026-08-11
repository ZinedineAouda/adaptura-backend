import asyncio
import sys
import os

# Ensure UTF-8 output encoding for Windows terminal
if sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

# Add root directory to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import engine, Base, AsyncSessionLocal
from app.models import User, UserRole, DirectMessage
from sqlalchemy.future import select
from sqlalchemy import func

async def main():
    print("=== Adaptura Student-Specialist Round-Robin Assignment Script ===")
    
    # 1. Ensure tables are created
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("[+] Verified DB tables (users, direct_messages, etc.) exist.")

    async with AsyncSessionLocal() as session:
        # 2. Get all specialists
        spec_res = await session.execute(
            select(User).filter(User.role == UserRole.SPECIALIST).order_by(User.created_at.asc())
        )
        specialists = spec_res.scalars().all()
        print(f"[+] Found {len(specialists)} specialists in database.")

        if not specialists:
            print("[-] Error: No specialists found in database! Please seed or register specialists first.")
            return

        # 3. Get all students
        stu_res = await session.execute(
            select(User).filter(User.role == UserRole.STUDENT).order_by(User.created_at.asc())
        )
        all_students = stu_res.scalars().all()
        print(f"[+] Found {len(all_students)} total students in database.")

        unassigned_students = [s for s in all_students if not s.assigned_specialist_id]
        print(f"[+] Found {len(unassigned_students)} unassigned students.")

        if not unassigned_students:
            print("[i] All students are already assigned!")
        else:
            # 4. Round-robin assignment
            num_specs = len(specialists)
            assigned_count = 0
            for i, student in enumerate(unassigned_students):
                spec = specialists[i % num_specs]
                student.assigned_specialist_id = spec.id
                assigned_count += 1

            await session.commit()
            print(f"[SUCCESS] Assigned {assigned_count} students to {num_specs} specialists via round-robin!")

        # 5. Print breakdown
        print("\n--- Assignment Distribution Breakdown ---")
        for spec in specialists:
            count_res = await session.execute(
                select(func.count(User.id)).filter(User.assigned_specialist_id == spec.id)
            )
            count = count_res.scalar() or 0
            print(f"  * Specialist: {spec.full_name:<25} ({spec.email:<30}) -> {count} assigned students")

        print("\nAssignment complete!")

if __name__ == "__main__":
    asyncio.run(main())
