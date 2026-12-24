import { createBrowserRouter } from 'react-router'
import { ErrorPage, NotFound } from './pages/ErrorPage'
import { Home } from './pages/Home'
import { Join } from './pages/Join'
import { Layout, MembersOnly } from './pages/Layout'
import { NewWorkspace } from './pages/NewWorkspace'
import { Workspace } from './pages/Workspace'

export const router = createBrowserRouter([
  {
    element: <Layout />,
    errorElement: (
      <main className="p-8">
        <ErrorPage />
      </main>
    ),
    children: [
      {
        errorElement: <ErrorPage />,
        children: [
          { path: 'join/:token', element: <Join /> },
          {
            element: <MembersOnly />,
            children: [
              { index: true, element: <Home /> },
              { path: 'new', element: <NewWorkspace /> },
              { path: 'w/:slug', element: <Workspace /> },
              { path: '*', element: <NotFound /> },
            ],
          },
        ],
      },
    ],
  },
])
