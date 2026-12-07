import {
  BookOpen,
  ArrowUpRight,
  ShieldCheck,
  ListChecks,
  MessagesSquare,
} from "lucide-react";
import { Link } from "react-router-dom";
import "./public-home.css";
export function PublicHome() {
  return (
    <div className="public-home">
      <a className="skip" href="#public-main">
        Skip to content
      </a>
      <header className="public-nav">
        <a className="brand" href="/" aria-label="ExaTest home">
          <span className="brand-mark">
            <BookOpen size={21} />
          </span>
          ExaTest
        </a>
        <nav aria-label="Public navigation">
          <a href="#teaching">Product tour</a>
          <a href="/docs/">Documentation</a>
          <Link className="button primary" to="/login">
            Teacher sign in
          </Link>
        </nav>
      </header>
      <main id="public-main">
        <section className="public-hero">
          <div>
            <h1>Make room for better tests.</h1>
            <p>
              Create, deliver and grade assessments in one shared workspace.
            </p>
            <div className="actions">
              <Link className="button primary" to="/login">
                Sign in to ExaTest
              </Link>
              <a className="button" href="/docs/start/teacher-quick-start/">
                Explore the teacher guide
              </a>
            </div>
          </div>
          <figure>
            <img
              src="/docs/assets/screens/proctor.webp"
              width="1004"
              height="678"
              alt="ExaTest live delivery controls and student progress, using fictional example records"
              fetchPriority="high"
            />
            <figcaption>
              A clear view of test day. Example classroom.
            </figcaption>
          </figure>
        </section>
        <section id="teaching" className="public-teaching">
          <div className="public-section-head">
            <h2>From the first question to feedback.</h2>
            <p>
              Keep the test, its delivery and the work students submit together.
            </p>
          </div>
          <div className="public-workflow">
            <article>
              <ListChecks size={24} />
              <h3>Build the assessment</h3>
              <p>
                Write seven question types, add images and points, and reuse
                student accounts.
              </p>
              <a href="/docs/teachers/tests/">Create your first test</a>
            </article>
            <article>
              <ShieldCheck size={24} />
              <h3>Deliver with control</h3>
              <p>
                Configure Safe Exam Browser on the website. Start together,
                pause, or adjust time.
              </p>
              <a href="/docs/delivery/setup/">Set up a delivery</a>
            </article>
            <article>
              <MessagesSquare size={24} />
              <h3>Stay close to the work</h3>
              <p>
                Answer students, review responses, mark anonymously, and release
                feedback when ready.
              </p>
              <a href="/docs/grading/review/">See review and grading</a>
            </article>
          </div>
        </section>
        <section className="public-student-tour">
          <figure>
            <img
              src="/docs/assets/screens/student-exam.webp"
              width="1128"
              height="764"
              loading="lazy"
              alt="Student exam with question navigation, remaining time and reading tools"
            />
            <figcaption>The student view. Example assessment.</figcaption>
          </figure>
          <div>
            <h2>Space to think. Tools to keep going.</h2>
            <p>
              Students can write rich essays, highlight, take notes and check
              their work before submitting. Saved attempts and recovery tools
              help them return after an interruption.
            </p>
            <a className="button" href="/docs/start/student-quick-start/">
              Read the student guide <ArrowUpRight size={16} />
            </a>
          </div>
        </section>
        <section className="public-docs-callout">
          <h2>A guide for every part of test day.</h2>
          <p>
            Follow classroom walkthroughs, look up a control, or visit the
            separate technical reference.
          </p>
          <a className="button primary" href="/docs/">
            Open documentation
          </a>
        </section>
      </main>
      <footer className="public-footer">
        <a className="brand" href="/">
          ExaTest
        </a>
        <p>Open source assessment software.</p>
        <a href="/docs/technical/contributing/">Source and GPL-3.0 license</a>
        <a href="/docs/">Documentation</a>
      </footer>
    </div>
  );
}
