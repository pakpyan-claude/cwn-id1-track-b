/**
 * B07 · /login — login-username · login-password · login-submit · login-error
 * แสดงฟอร์มเสมอแม้ล็อกอินอยู่แล้ว (สลับบัญชีได้) · ?error=1 มาจาก form fallback ของ /api/auth/login
 */
import LoginForm from "./LoginForm";

export const dynamic = "force-dynamic";

export default async function LoginPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const sp = await searchParams;
  const initialError = sp.error ? "ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง" : null;
  return (
    <section className="narrow">
      <h1>เข้าสู่ระบบ</h1>
      <LoginForm initialError={initialError} />
    </section>
  );
}
